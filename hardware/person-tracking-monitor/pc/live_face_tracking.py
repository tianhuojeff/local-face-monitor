#!/usr/bin/env python3
"""Track the registered owner with the USB camera and ESP32 pan/tilt head."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import serial

from tracking_controller import AxisConfig, PanTiltController


PROJECT_DIR = Path(__file__).resolve().parents[1]
FACE_MONITOR_DIR = PROJECT_DIR.parents[1] / "face_monitor"
if not FACE_MONITOR_DIR.is_dir() and (
    PROJECT_DIR.parents[1] / "face_monitor.py"
).is_file():
    FACE_MONITOR_DIR = PROJECT_DIR.parents[1]
if str(FACE_MONITOR_DIR) not in sys.path:
    sys.path.insert(0, str(FACE_MONITOR_DIR))

from face_monitor import (  # noqa: E402
    FaceEngine,
    configure_logging,
    load_owner_profile,
    max_owner_similarity,
    open_camera,
    show_return_summary,
    write_unknown_event,
)


DISPLAY_STATES = {"OWNER", "UNKNOWN", "WAITING", "CAMERA"}


def format_display_message(
    sequence: int,
    state: str,
    pan: float,
    tilt: float,
    camera_ok: bool,
    servo_link_on: bool,
) -> bytes:
    safe_state = state if state in DISPLAY_STATES else "WAITING"
    safe_pan = min(180, max(0, int(round(pan))))
    safe_tilt = min(180, max(0, int(round(tilt))))
    return (
        f"V1|{max(0, int(sequence))}|{safe_state}|{safe_pan}|{safe_tilt}|"
        f"{int(bool(camera_ok))}|{int(bool(servo_link_on))}\n"
    ).encode("ascii")


@dataclass
class OwnerGate:
    """Require multiple OWNER hits, but tolerate brief misses after confirmation."""

    confirm_frames: int
    lost_timeout: float
    streak: int = 0
    confirmed: bool = False
    last_seen: float = float("-inf")

    def observe(self, owner_found: bool, now: float) -> bool:
        if owner_found:
            self.streak += 1
            self.last_seen = now
            if self.streak >= self.confirm_frames:
                self.confirmed = True
        elif not self.confirmed:
            # Before confirmation, hits must be consecutive.
            self.streak = 0
        elif now - self.last_seen >= self.lost_timeout:
            self.streak = 0
            self.confirmed = False
        return self.confirmed


@dataclass
class VisitorEventState:
    """State machine compatible with the existing face_monitor event contract."""

    confirm_frames: int
    cooldown: float
    away_seconds: float
    unknown_streak: int = 0
    last_event: float = float("-inf")
    owner_streak: int = 0
    last_owner_seen: float = 0.0
    owner_is_away: bool = False
    pending_events: int = 0
    latest_unknown_time: str = ""

    def observe(
        self,
        owner_visible: bool,
        unknown_visible: bool,
        now: float,
    ) -> tuple[bool, tuple[int, str] | None]:
        if owner_visible:
            self.owner_streak += 1
            self.last_owner_seen = now
        else:
            self.owner_streak = 0
            if now - self.last_owner_seen >= self.away_seconds:
                self.owner_is_away = True

        self.unknown_streak = self.unknown_streak + 1 if unknown_visible else 0
        should_record = (
            self.unknown_streak >= self.confirm_frames
            and now - self.last_event >= self.cooldown
        )
        if should_record:
            self.last_event = now
            self.unknown_streak = 0

        summary = None
        if self.owner_is_away and self.owner_streak >= 3:
            summary = (self.pending_events, self.latest_unknown_time)
            self.pending_events = 0
            self.latest_unknown_time = ""
            self.owner_is_away = False
        return should_record, summary

    def event_written(self, timestamp: str) -> None:
        self.pending_events += 1
        self.latest_unknown_time = timestamp


class ServoLink:
    def __init__(self, port: str, baudrate: int = 115200) -> None:
        self.serial = serial.Serial(
            port,
            baudrate,
            timeout=0,
            write_timeout=0.5,
            dsrdtr=False,
            rtscts=False,
        )
        # CH340 auto-reset wiring can hold an ESP32-S3 in reset/boot mode when
        # modem-control lines stay asserted. Release both lines explicitly.
        self.serial.dtr = False
        self.serial.rts = False
        # Opening the CH340 port resets the ESP32. Let the formal firmware boot.
        time.sleep(1.8)
        self.serial.reset_input_buffer()
        self.sequence = max(1, int(time.time()))
        self.enabled = False

    def _write(self, payload: dict[str, object]) -> None:
        payload = {"v": 1, "seq": self.sequence, **payload}
        self.sequence += 1
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        self.serial.write(line.encode("utf-8"))

    def move(self, pan: float, tilt: float) -> None:
        self._write(
            {
                "enabled": True,
                "pan": round(pan, 2),
                "tilt": round(tilt, 2),
                "state": "OWNER",
                "camera_ok": True,
            }
        )
        self.enabled = True

    def disable(self, state: str = "WAITING") -> None:
        if self.serial.is_open:
            self._write(
                {
                    "enabled": False,
                    "state": state,
                    "camera_ok": state != "CAMERA",
                }
            )
            self.serial.flush()
        self.enabled = False

    def status(self, state: str) -> None:
        self.disable(state)

    def close(self) -> None:
        try:
            self.disable()
        finally:
            self.serial.close()


class DisplayLink:
    """Best-effort UNO display link; failures never affect tracking safety."""

    def __init__(self, port: str, baudrate: int = 115200, serial_factory=None):
        factory = serial_factory or serial.Serial
        self.serial = factory(
            port,
            baudrate,
            timeout=0,
            write_timeout=0.2,
            dsrdtr=False,
            rtscts=False,
        )
        self.serial.dtr = False
        self.serial.rts = False
        time.sleep(2.0)
        self.serial.reset_input_buffer()
        self.sequence = 1
        self.available = True

    def send(
        self,
        state: str,
        pan: float,
        tilt: float,
        camera_ok: bool,
        servo_link_on: bool,
    ) -> bool:
        if not self.available:
            return False
        try:
            payload = format_display_message(
                self.sequence,
                state,
                pan,
                tilt,
                camera_ok,
                servo_link_on,
            )
            self.sequence += 1
            self.serial.write(payload)
            return True
        except Exception:
            logging.exception("UNO 显示串口失效；跟踪与舵机继续运行")
            self.available = False
            try:
                self.serial.close()
            except Exception:
                pass
            return False

    def close(self) -> None:
        if self.available:
            self.serial.close()
        self.available = False


def open_display_link(
    port: str | None,
    baudrate: int = 115200,
    serial_factory=None,
) -> DisplayLink | None:
    if not port:
        return None
    try:
        return DisplayLink(port, baudrate, serial_factory)
    except Exception:
        logging.exception(
            "无法打开 UNO 显示串口 %s；将无屏继续跟踪",
            port,
        )
        return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Track only the locally registered owner with the pan/tilt camera."
    )
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--port", default="COM7")
    parser.add_argument("--detector-threshold", type=float, default=0.60)
    parser.add_argument("--threshold", type=float, default=0.32)
    parser.add_argument("--confirm-frames", type=int, default=2)
    parser.add_argument("--process-every", type=int, default=2)
    parser.add_argument("--lost-timeout", type=float, default=0.6)
    parser.add_argument("--event-confirm-frames", type=int, default=5)
    parser.add_argument("--event-cooldown", type=float, default=30.0)
    parser.add_argument("--away-seconds", type=float, default=15.0)
    parser.add_argument("--no-snapshot", action="store_true")
    parser.add_argument("--display-port")
    parser.add_argument("--display-baud", type=int, default=115200)
    parser.add_argument("--invert-pan", action="store_true")
    parser.add_argument("--no-invert-tilt", action="store_true")
    parser.add_argument(
        "--rotate",
        choices=("none", "cw", "ccw", "180"),
        default="none",
        help="Rotate the camera image before face detection.",
    )
    parser.add_argument("--headless", action="store_true")
    return parser.parse_args()


def rotate_frame(frame, rotation: str):
    if rotation == "cw":
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotation == "ccw":
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if rotation == "180":
        return cv2.rotate(frame, cv2.ROTATE_180)
    return frame


def map_face_to_source(face, source_shape, rotation: str):
    """Map a YuNet face row from a rotated image back to the source image."""
    source_height, source_width = source_shape[:2]
    mapped = face.copy()
    x, y, width, height = map(float, face[:4])
    if rotation == "cw":
        mapped[:4] = (y, source_height - (x + width), height, width)
    elif rotation == "ccw":
        mapped[:4] = (source_width - (y + height), x, height, width)
    elif rotation == "180":
        mapped[:4] = (
            source_width - (x + width),
            source_height - (y + height),
            width,
            height,
        )
    else:
        mapped[:4] = (x, y, width, height)
    return mapped


def recognize_orientation(
    engine,
    source_frame,
    owner_profile,
    owner_threshold: float,
    rotation: str,
):
    """Recognize faces in one roll orientation and return source coordinates."""
    detection_frame = rotate_frame(source_frame, rotation)
    labels = []
    owner_candidates = []
    for face in engine.detect(detection_frame):
        feature = engine.embedding(detection_frame, face)
        similarity = max_owner_similarity(feature, owner_profile)
        label = "OWNER" if similarity >= owner_threshold else "UNKNOWN"
        mapped_face = map_face_to_source(face, source_frame.shape, rotation)
        labels.append((mapped_face, label, similarity))
        if label == "OWNER":
            area = float(mapped_face[2] * mapped_face[3])
            owner_candidates.append((area, mapped_face, similarity))
    return labels, owner_candidates


def warm_up_camera(camera: cv2.VideoCapture, frame_count: int = 20) -> None:
    """Discard unstable startup frames and require at least one usable image."""
    usable_frames = 0
    for _ in range(frame_count):
        ok, frame = camera.read()
        if ok and frame is not None and float(frame.mean()) > 2.0:
            usable_frames += 1
        time.sleep(0.03)
    if usable_frames == 0:
        raise RuntimeError("camera opened but returned no usable image")


def run(args: argparse.Namespace) -> int:
    configure_logging()
    owner_profile = load_owner_profile()
    engine = FaceEngine()
    engine.detector.setScoreThreshold(args.detector_threshold)
    camera = open_camera(args.camera)
    warm_up_camera(camera)
    link = ServoLink(args.port)
    display_link = open_display_link(args.display_port, args.display_baud)
    controller = PanTiltController(
        pan=AxisConfig(20.0, 160.0, 22.0, 55.0, invert=args.invert_pan),
        tilt=AxisConfig(
            35.0,
            135.0,
            18.0,
            45.0,
            invert=not args.no_invert_tilt,
        ),
        deadband=0.08,
    )

    frame_number = 0
    owner_gate = OwnerGate(args.confirm_frames, args.lost_timeout)
    event_state = VisitorEventState(
        args.event_confirm_frames,
        args.event_cooldown,
        args.away_seconds,
        last_owner_seen=time.monotonic(),
    )
    last_control_time = time.monotonic()
    state = "WAITING_OWNER"
    labels: list[tuple[object, str, float]] = []
    target_face = None
    roll_orientation = "none"
    roll_rescan_countdown = 0
    bad_frame_streak = 0
    last_display_status = float("-inf")
    last_uno_status = float("-inf")

    print(
        f"Tracking started: camera={args.camera} port={args.port}. "
        "Only OWNER is followed; press q or Esc to stop.",
        flush=True,
    )
    try:
        while True:
            ok, frame = camera.read()
            frame_is_black = (
                ok
                and frame is not None
                and float(frame.mean()) <= 2.0
            )
            if not ok or frame is None or frame_is_black:
                bad_frame_streak += 1
                state = "CAMERA_RECOVERING"
                if link.enabled:
                    link.disable("CAMERA")
                if bad_frame_streak >= 5:
                    camera.release()
                    time.sleep(0.5)
                    try:
                        camera = open_camera(args.camera)
                        warm_up_camera(camera, frame_count=12)
                        bad_frame_streak = 0
                        state = "WAITING_OWNER"
                    except Exception:
                        time.sleep(0.5)
                time.sleep(0.1)
                continue
            bad_frame_streak = 0
            frame = rotate_frame(frame, args.rotate)

            frame_number += 1
            now = time.monotonic()
            if frame_number % max(1, args.process_every) == 0:
                # Upright is always preferred. A locked roll direction is tried
                # next; the other directions are rescanned only when needed.
                labels, owner_candidates = recognize_orientation(
                    engine,
                    frame,
                    owner_profile,
                    args.threshold,
                    "none",
                )
                matched_orientation = "none" if owner_candidates else None

                if not owner_candidates and roll_orientation != "none":
                    rolled_labels, owner_candidates = recognize_orientation(
                        engine,
                        frame,
                        owner_profile,
                        args.threshold,
                        roll_orientation,
                    )
                    if owner_candidates:
                        labels = rolled_labels
                        matched_orientation = roll_orientation

                should_rescan = (
                    not owner_candidates
                    and roll_rescan_countdown <= 0
                )
                if should_rescan:
                    fallback_labels = labels
                    for orientation in ("cw", "ccw", "180"):
                        if orientation == roll_orientation:
                            continue
                        rolled_labels, rolled_candidates = recognize_orientation(
                            engine,
                            frame,
                            owner_profile,
                            args.threshold,
                            orientation,
                        )
                        if rolled_candidates:
                            labels = rolled_labels
                            owner_candidates = rolled_candidates
                            matched_orientation = orientation
                            break
                        if rolled_labels and (
                            not fallback_labels
                            or max(item[2] for item in rolled_labels)
                            > max(item[2] for item in fallback_labels)
                        ):
                            fallback_labels = rolled_labels
                    if not owner_candidates:
                        labels = fallback_labels
                    roll_rescan_countdown = 3
                else:
                    roll_rescan_countdown -= 1

                if owner_candidates:
                    _, target_face, _ = max(owner_candidates, key=lambda item: item[0])
                    roll_orientation = matched_orientation or "none"
                else:
                    target_face = None
                owner_confirmed = owner_gate.observe(
                    target_face is not None,
                    now,
                )

                if target_face is not None and owner_confirmed:
                    x, y, width, height = map(float, target_face[:4])
                    dt = min(0.25, max(0.01, now - last_control_time))
                    pan, tilt = controller.update(
                        x + width / 2.0,
                        y + height / 2.0,
                        frame.shape[1],
                        frame.shape[0],
                        dt,
                    )
                    link.move(pan, tilt)
                    last_control_time = now
                    state = "TRACKING_OWNER"
                elif link.enabled and not owner_confirmed:
                    link.disable()
                    state = "OWNER_LOST"
                elif not link.enabled:
                    state = "WAITING_OWNER"

                if not link.enabled and now - last_display_status >= 0.5:
                    display_state = (
                        "UNKNOWN"
                        if any(label == "UNKNOWN" for _, label, _ in labels)
                        else "WAITING"
                    )
                    link.status(display_state)
                    last_display_status = now

                unknown_scores = [
                    similarity
                    for _, label, similarity in labels
                    if label == "UNKNOWN"
                ]
                should_record, return_summary = event_state.observe(
                    bool(owner_candidates),
                    bool(unknown_scores),
                    now,
                )
                if should_record and unknown_scores:
                    evidence = frame.copy()
                    for face, label, similarity in labels:
                        x, y, width, height = map(int, face[:4])
                        color = (0, 255, 0) if label == "OWNER" else (0, 0, 255)
                        cv2.rectangle(
                            evidence,
                            (x, y),
                            (x + width, y + height),
                            color,
                            2,
                        )
                        cv2.putText(
                            evidence,
                            f"{label} {similarity:.2f}",
                            (x, max(20, y - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            color,
                            2,
                        )
                    try:
                        write_unknown_event(
                            evidence,
                            len(labels),
                            max(unknown_scores),
                            not args.no_snapshot,
                        )
                    except Exception:
                        logging.exception(
                            "记录陌生人事件失败；跟踪将继续运行"
                        )
                    else:
                        event_state.event_written(
                            datetime.now().astimezone().strftime(
                                "%Y-%m-%d %H:%M:%S"
                            )
                        )
                if return_summary is not None:
                    show_return_summary(*return_summary)

                if display_link is not None and now - last_uno_status >= 0.5:
                    uno_state = (
                        "OWNER"
                        if target_face is not None and owner_confirmed
                        else (
                            "UNKNOWN"
                            if any(label == "UNKNOWN" for _, label, _ in labels)
                            else "WAITING"
                        )
                    )
                    display_link.send(
                        uno_state,
                        controller.pan_angle,
                        controller.tilt_angle,
                        True,
                        link.enabled,
                    )
                    last_uno_status = now

            if not args.headless:
                display = frame.copy()
                for face, label, similarity in labels:
                    x, y, width, height = map(int, face[:4])
                    color = (0, 255, 0) if label == "OWNER" else (0, 0, 255)
                    cv2.rectangle(
                        display,
                        (x, y),
                        (x + width, y + height),
                        color,
                        2,
                    )
                    cv2.putText(
                        display,
                        f"{label} {similarity:.2f}",
                        (x, max(20, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        color,
                        2,
                    )

                frame_height, frame_width = display.shape[:2]
                center_x, center_y = frame_width // 2, frame_height // 2
                half_deadband_x = int(frame_width * controller.deadband / 2.0)
                half_deadband_y = int(frame_height * controller.deadband / 2.0)
                cv2.rectangle(
                    display,
                    (center_x - half_deadband_x, center_y - half_deadband_y),
                    (center_x + half_deadband_x, center_y + half_deadband_y),
                    (255, 255, 0),
                    1,
                )
                cv2.putText(
                    display,
                    f"{state} roll={roll_orientation}  "
                    f"pan={controller.pan_angle:.1f} tilt={controller.tilt_angle:.1f}",
                    (15, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2,
                )
                cv2.imshow("Owner Face Tracking - q to quit", display)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        try:
            link.close()
        finally:
            if display_link is not None:
                display_link.close()
            camera.release()
            cv2.destroyAllWindows()
    return 0


def main() -> int:
    args = parse_args()
    try:
        return run(args)
    except Exception as exc:
        print(f"Tracking failed: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
