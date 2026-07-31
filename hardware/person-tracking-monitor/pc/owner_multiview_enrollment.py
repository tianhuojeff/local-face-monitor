#!/usr/bin/env python3
"""Safely append multi-pose OWNER embeddings from the external USB camera."""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


PROJECT_DIR = Path(__file__).resolve().parents[1]
FACE_MONITOR_DIR = PROJECT_DIR.parents[1] / "face_monitor"
if not FACE_MONITOR_DIR.is_dir() and (
    PROJECT_DIR.parents[1] / "face_monitor.py"
).is_file():
    FACE_MONITOR_DIR = PROJECT_DIR.parents[1]
if str(FACE_MONITOR_DIR) not in sys.path:
    sys.path.insert(0, str(FACE_MONITOR_DIR))

from face_monitor import (  # noqa: E402
    OWNER_PROFILE,
    FaceEngine,
    load_owner_profile,
    max_owner_similarity,
    open_camera,
)
from live_face_tracking import map_face_to_source, rotate_frame  # noqa: E402


STAGES = (
    "FRONT",
    "LEFT",
    "RIGHT",
    "UP",
    "DOWN",
    "ROLL LEFT",
    "ROLL RIGHT",
)
ORIENTATIONS = ("none", "cw", "ccw", "180")


def stage_for_elapsed(elapsed: float, total_seconds: float) -> tuple[int, str]:
    fraction = min(0.999999, max(0.0, elapsed / max(total_seconds, 0.001)))
    index = min(len(STAGES) - 1, int(fraction * len(STAGES)))
    return index, STAGES[index]


def sharpness_score(image: np.ndarray) -> float:
    if image.size == 0:
        return 0.0
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def normalize_feature(feature: np.ndarray) -> np.ndarray:
    feature = np.asarray(feature, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(feature))
    if norm <= 0.0:
        raise ValueError("zero-length face embedding")
    return feature / norm


def candidate_allowed(
    feature: np.ndarray,
    owner_profile: np.ndarray,
    pending: list[np.ndarray],
    identity_threshold: float,
    duplicate_threshold: float,
) -> tuple[bool, float, float]:
    feature = normalize_feature(feature)
    identity_similarity = max_owner_similarity(feature, owner_profile)
    if identity_similarity < identity_threshold:
        return False, identity_similarity, 0.0
    references = [*owner_profile, *pending]
    duplicate_similarity = max(
        (float(np.dot(feature, normalize_feature(old))) for old in references),
        default=-1.0,
    )
    return (
        duplicate_similarity < duplicate_threshold,
        identity_similarity,
        duplicate_similarity,
    )


def safe_append_embeddings(owner: np.ndarray, pending: list[np.ndarray]) -> Path | None:
    if not pending:
        return None
    OWNER_PROFILE.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = OWNER_PROFILE.with_name(
        f"owner_embeddings_{stamp}.before_multiview.npy"
    )
    with backup.open("wb") as handle:
        np.save(handle, owner.astype(np.float32))
    updated = np.vstack((owner, np.stack(pending))).astype(np.float32)
    temporary = OWNER_PROFILE.with_name(
        f".{OWNER_PROFILE.name}.{os.getpid()}.tmp"
    )
    try:
        with temporary.open("wb") as handle:
            np.save(handle, updated)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, OWNER_PROFILE)
    finally:
        if temporary.exists():
            temporary.unlink()
    return backup


def best_candidate(
    engine: FaceEngine,
    frame: np.ndarray,
    owner: np.ndarray,
    pending: list[np.ndarray],
    identity_threshold: float,
    duplicate_threshold: float,
    min_face_size: int,
    min_sharpness: float,
):
    best = None
    for orientation in ORIENTATIONS:
        detection_frame = rotate_frame(frame, orientation)
        faces = engine.detect(detection_frame)
        if len(faces) != 1:
            continue
        face = faces[0]
        if min(float(face[2]), float(face[3])) < min_face_size:
            continue
        x, y, width, height = map(int, face[:4])
        crop = detection_frame[
            max(0, y): max(0, y + height),
            max(0, x): max(0, x + width),
        ]
        clarity = sharpness_score(crop)
        if clarity < min_sharpness:
            continue
        feature = normalize_feature(engine.embedding(detection_frame, face))
        allowed, identity, duplicate = candidate_allowed(
            feature,
            owner,
            pending,
            identity_threshold,
            duplicate_threshold,
        )
        mapped_face = map_face_to_source(face, frame.shape, orientation)
        item = (
            allowed,
            identity,
            clarity,
            mapped_face,
            feature,
            orientation,
            duplicate,
        )
        if best is None or (allowed, identity, clarity) > (
            best[0],
            best[1],
            best[2],
        ):
            best = item
        if allowed:
            break
    return best


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Interactive multi-view OWNER enrollment")
    parser.add_argument("--camera", type=int, default=1)
    parser.add_argument("--duration", type=float, default=20.0)
    parser.add_argument("--detector-threshold", type=float, default=0.60)
    parser.add_argument("--identity-threshold", type=float, default=0.32)
    parser.add_argument("--duplicate-threshold", type=float, default=0.985)
    parser.add_argument("--min-face-size", type=int, default=90)
    parser.add_argument("--min-sharpness", type=float, default=45.0)
    parser.add_argument("--per-stage", type=int, default=4)
    parser.add_argument("--max-total", type=int, default=28)
    return parser.parse_args()


def run(args: argparse.Namespace) -> int:
    owner = load_owner_profile()
    engine = FaceEngine()
    engine.detector.setScoreThreshold(args.detector_threshold)
    camera = open_camera(args.camera)
    pending: list[np.ndarray] = []
    stage_counts = [0] * len(STAGES)
    last_capture = float("-inf")
    state = "READY"
    countdown_started = 0.0
    collection_started = 0.0
    completed = False
    saved = False
    backup = None
    status = "Press SPACE to start; Q/Esc cancels without changes"

    try:
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                time.sleep(0.03)
                continue
            now = time.monotonic()
            display = frame.copy()

            if state == "COUNTDOWN":
                remaining = 3 - int(now - countdown_started)
                status = f"Starting in {max(1, remaining)}..."
                if now - countdown_started >= 3.0:
                    state = "COLLECTING"
                    collection_started = now
            elif state == "COLLECTING":
                elapsed = now - collection_started
                if elapsed >= args.duration or len(pending) >= args.max_total:
                    backup = safe_append_embeddings(owner, pending)
                    saved = bool(pending)
                    completed = True
                    state = "DONE"
                    status = (
                        f"Done: added {len(pending)} embeddings. "
                        "Press Q/Esc/SPACE to close"
                    )
                else:
                    stage_index, stage_name = stage_for_elapsed(
                        elapsed,
                        args.duration,
                    )
                    status = f"{stage_name}  {stage_counts[stage_index]}/{args.per_stage}"
                    candidate = best_candidate(
                        engine,
                        frame,
                        owner,
                        pending,
                        args.identity_threshold,
                        args.duplicate_threshold,
                        args.min_face_size,
                        args.min_sharpness,
                    )
                    if candidate is not None:
                        (
                            allowed,
                            identity,
                            clarity,
                            face,
                            feature,
                            orientation,
                            duplicate,
                        ) = candidate
                        x, y, width, height = map(int, face[:4])
                        color = (0, 255, 0) if allowed else (0, 165, 255)
                        cv2.rectangle(
                            display,
                            (x, y),
                            (x + width, y + height),
                            color,
                            2,
                        )
                        cv2.putText(
                            display,
                            f"id={identity:.2f} roll={orientation}",
                            (x, max(25, y - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            color,
                            2,
                        )
                        if (
                            allowed
                            and stage_counts[stage_index] < args.per_stage
                            and now - last_capture >= 0.35
                        ):
                            pending.append(feature)
                            stage_counts[stage_index] += 1
                            last_capture = now

            cv2.putText(
                display,
                state,
                (15, 32),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )
            cv2.putText(
                display,
                status,
                (15, 65),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (255, 255, 255),
                2,
            )
            cv2.putText(
                display,
                f"New embeddings: {len(pending)}/{args.max_total}",
                (15, 95),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (255, 255, 255),
                2,
            )
            cv2.imshow("OWNER Multi-view Enrollment", display)
            key = cv2.waitKey(1) & 0xFF
            if state == "READY" and key == ord(" "):
                state = "COUNTDOWN"
                countdown_started = now
            elif state == "DONE" and key in (ord(" "), ord("q"), 27):
                break
            elif state != "DONE" and key in (ord("q"), 27):
                pending.clear()
                break
            if cv2.getWindowProperty(
                "OWNER Multi-view Enrollment",
                cv2.WND_PROP_VISIBLE,
            ) < 1:
                if not completed:
                    pending.clear()
                break
    finally:
        camera.release()
        cv2.destroyAllWindows()

    if saved:
        print(
            f"OWNER enrollment complete: {len(owner)} -> "
            f"{len(owner) + len(pending)}; backup={backup}",
            flush=True,
        )
    else:
        print("OWNER enrollment exited without template changes.", flush=True)
    return 0


def main() -> int:
    return run(parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
