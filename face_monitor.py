#!/usr/bin/env python3
"""Local owner-vs-unknown face monitor using OpenCV YuNet and SFace."""

from __future__ import annotations

import argparse
import ctypes
import csv
import json
import logging
import os
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


BASE_DIR = Path(__file__).resolve().parent
# OpenCV 4.x on Windows cannot reliably load ONNX files from a Unicode path.
# Keep the model cache in an ASCII-only path; private profiles/logs stay in-project.
MODEL_DIR = Path.home() / ".cache" / "codex_face_monitor_models"
DATA_DIR = BASE_DIR / "data"
PROFILE_DIR = DATA_DIR / "profiles"
VISITOR_DIR = Path.home() / "Desktop" / "陌生人来访记录"
EVENT_DIR = VISITOR_DIR
SNAPSHOT_DIR = VISITOR_DIR / "证据截图"
OWNER_PROFILE = PROFILE_DIR / "owner_embeddings.npy"
CSV_LOG = EVENT_DIR / "events.csv"
JSONL_LOG = EVENT_DIR / "events.jsonl"
RUN_LOG = DATA_DIR / "monitor.log"

YUNET_FILE = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_FILE = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
MODEL_URLS = {
    YUNET_FILE: "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    SFACE_FILE: "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}
RETURN_NOTICE_TITLE = "返桌检查"


def ensure_dirs() -> None:
    for path in (MODEL_DIR, PROFILE_DIR, EVENT_DIR, SNAPSHOT_DIR):
        path.mkdir(parents=True, exist_ok=True)


def configure_logging() -> None:
    ensure_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(RUN_LOG, encoding="utf-8"), logging.StreamHandler()],
    )


def ensure_models() -> None:
    ensure_dirs()
    for target, url in MODEL_URLS.items():
        if target.exists() and target.stat().st_size > 100_000:
            continue
        logging.info("正在下载官方模型：%s", target.name)
        temp = target.with_suffix(target.suffix + ".part")
        try:
            urllib.request.urlretrieve(url, temp)
            temp.replace(target)
        finally:
            if temp.exists():
                temp.unlink()


class FaceEngine:
    def __init__(self) -> None:
        ensure_models()
        # Keep tilted/upward-looking faces that the former 0.90 score dropped.
        self.detector = cv2.FaceDetectorYN.create(str(YUNET_FILE), "", (320, 320), 0.75, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(SFACE_FILE), "")

    def detect(self, frame: np.ndarray) -> list[np.ndarray]:
        height, width = frame.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(frame)
        if faces is None:
            return []
        return sorted(list(faces), key=lambda f: float(f[2] * f[3]), reverse=True)

    def embedding(self, frame: np.ndarray, face: np.ndarray) -> np.ndarray:
        aligned = self.recognizer.alignCrop(frame, face)
        feature = self.recognizer.feature(aligned).flatten().astype(np.float32)
        norm = float(np.linalg.norm(feature))
        if norm == 0:
            raise ValueError("无法提取有效人脸特征")
        return feature / norm


def open_camera(index: int) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开摄像头 {index}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cap


def load_owner_profile() -> np.ndarray:
    if not OWNER_PROFILE.exists():
        raise RuntimeError("尚未注册本人，请先运行：python face_monitor.py register owner")
    embeddings = np.load(OWNER_PROFILE, allow_pickle=False)
    if embeddings.ndim != 2 or len(embeddings) < 3:
        raise RuntimeError("本人人脸模板无效，请重新注册")
    return embeddings.astype(np.float32)


def max_owner_similarity(feature: np.ndarray, owner_embeddings: np.ndarray) -> float:
    return float(np.max(owner_embeddings @ feature))


def cmd_register(camera: int, samples: int) -> int:
    engine = FaceEngine()
    cap = open_camera(camera)
    collected: list[np.ndarray] = []
    last_capture = 0.0
    logging.info("开始注册本人。请按窗口提示缓慢改变角度；按 q 可取消。")
    try:
        while len(collected) < samples:
            ok, frame = cap.read()
            if not ok:
                continue
            faces = engine.detect(frame)
            display = frame.copy()
            progress = len(collected) / max(samples, 1)
            if progress < 0.2:
                pose_prompt = "LOOK STRAIGHT"
            elif progress < 0.4:
                pose_prompt = "LOOK UP SLOWLY"
            elif progress < 0.6:
                pose_prompt = "LOOK DOWN SLOWLY"
            elif progress < 0.8:
                pose_prompt = "TURN LEFT SLOWLY"
            else:
                pose_prompt = "TURN RIGHT SLOWLY"
            message = "Only one face should be visible"
            if len(faces) == 1:
                face = faces[0]
                x, y, w, h = map(int, face[:4])
                cv2.rectangle(display, (x, y), (x + w, y + h), (0, 255, 0), 2)
                message = pose_prompt
                now = time.monotonic()
                if w >= 100 and h >= 100 and now - last_capture >= 0.35:
                    feature = engine.embedding(frame, face)
                    if not collected or max(abs(float(np.dot(feature, old))) for old in collected) < 0.999:
                        collected.append(feature)
                        last_capture = now
            cv2.putText(display, f"OWNER samples: {len(collected)}/{samples}", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
            cv2.putText(display, message, (15, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.imshow("Register Owner - press q to cancel", display)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
    if len(collected) < max(3, min(samples, 8)):
        logging.error("有效样本不足，未覆盖旧模板（采集 %d 张）", len(collected))
        return 1
    ensure_dirs()
    np.save(OWNER_PROFILE, np.stack(collected))
    logging.info("本人注册完成：%d 张特征模板", len(collected))
    return 0


def cmd_add_owner_image(image_path: Path) -> int:
    """Append one confirmed owner pose from an existing image."""
    if not image_path.is_file():
        raise RuntimeError(f"图片不存在：{image_path}")
    encoded = np.fromfile(image_path, dtype=np.uint8)
    frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if frame is None:
        raise RuntimeError(f"无法读取图片：{image_path}")

    engine = FaceEngine()
    faces = engine.detect(frame)
    if len(faces) != 1:
        raise RuntimeError(f"必须且只能检测到一张人脸，当前检测到 {len(faces)} 张")
    feature = engine.embedding(frame, faces[0])
    owner = load_owner_profile()
    before_similarity = max_owner_similarity(feature, owner)
    if before_similarity >= 0.95:
        logging.info("该姿态已被本人模板充分覆盖（相似度 %.3f），无需重复添加", before_similarity)
        return 0

    backup = OWNER_PROFILE.with_name(f"owner_embeddings_{datetime.now():%Y%m%d_%H%M%S}.bak.npy")
    np.save(backup, owner)
    updated = np.vstack((owner, feature.reshape(1, -1))).astype(np.float32)
    np.save(OWNER_PROFILE, updated)
    logging.info(
        "已追加本人图片模板：原相似度 %.3f，模板数 %d -> %d，备份=%s",
        before_similarity,
        len(owner),
        len(updated),
        backup,
    )
    return 0


def write_unknown_event(frame: np.ndarray, face_count: int, similarity: float, save_snapshot: bool) -> str:
    ensure_dirs()
    event_id = uuid.uuid4().hex[:12]
    timestamp = datetime.now().astimezone()
    snapshot_path = ""
    if save_snapshot:
        filename = f"{timestamp:%Y%m%d_%H%M%S}_{event_id}.jpg"
        target = SNAPSHOT_DIR / filename
        try:
            # imencode + tofile is reliable with Chinese Windows paths, while
            # cv2.imwrite may silently fail on some OpenCV builds.
            encoded_ok, encoded = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90]
            )
            if not encoded_ok:
                raise RuntimeError("OpenCV JPEG encoding failed")
            encoded.tofile(target)
            if not target.exists() or target.stat().st_size == 0:
                raise RuntimeError("snapshot file was not written")
            # Evidence lives on Desktop, outside BASE_DIR. Store the absolute
            # path instead of trying to force an invalid project-relative path.
            snapshot_path = str(target.resolve())
        except Exception:
            logging.exception("保存陌生人证据截图失败；监控将继续运行")
    record = {
        "event_id": event_id,
        "timestamp": timestamp.isoformat(timespec="seconds"),
        "event": "unknown_face",
        "face_count": face_count,
        "max_owner_similarity": round(similarity, 4),
        "snapshot": snapshot_path,
    }
    try:
        new_csv = not CSV_LOG.exists()
        with CSV_LOG.open("a", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=record.keys())
            if new_csv:
                writer.writeheader()
            writer.writerow(record)
    except Exception:
        logging.exception("写入陌生人 CSV 日志失败；监控将继续运行")
    try:
        with JSONL_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        logging.exception("写入陌生人 JSONL 日志失败；监控将继续运行")
    logging.warning("记录陌生人事件 %s（人脸数=%d）", event_id, face_count)
    return event_id


def show_return_summary(event_count: int, latest_time: str) -> None:
    """Show a non-blocking Windows prompt when the owner returns."""
    def worker() -> None:
        try:
            import tkinter as tk
            from tkinter import messagebox

            previous = ctypes.windll.user32.FindWindowW(None, RETURN_NOTICE_TITLE)
            if previous:
                ctypes.windll.user32.PostMessageW(previous, 0x0010, 0, 0)
                time.sleep(0.15)
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            if event_count:
                message = (
                    f"你离开桌面期间检测到 {event_count} 次陌生人来访。\n"
                    f"最近一次：{latest_time}\n\n是否打开来访记录？"
                )
                if messagebox.askyesno(RETURN_NOTICE_TITLE, message, parent=root):
                    os.startfile(VISITOR_DIR)
            else:
                messagebox.showinfo(
                    RETURN_NOTICE_TITLE,
                    "你离开桌面期间，未检测到陌生人来访。",
                    parent=root,
                )
            root.destroy()
        except Exception:
            logging.exception("显示返桌提醒失败")

    threading.Thread(target=worker, name="visitor-summary", daemon=True).start()


def cmd_monitor(camera: int, threshold: float, confirm_frames: int, cooldown: float, headless: bool, save_snapshot: bool, process_every: int, away_seconds: float) -> int:
    owner = load_owner_profile()
    engine = FaceEngine()
    cap = open_camera(camera)
    streak = 0
    last_event = -cooldown
    frame_number = 0
    labels: list[tuple[np.ndarray, str, float]] = []
    owner_streak = 0
    last_owner_seen = time.monotonic()
    owner_is_away = False
    pending_events = 0
    latest_unknown_time = ""
    logging.info("监控启动：threshold=%.3f confirm_frames=%d cooldown=%.1fs", threshold, confirm_frames, cooldown)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                logging.error("摄像头读取失败")
                time.sleep(0.1)
                continue
            frame_number += 1
            if frame_number % max(1, process_every) == 0:
                faces = engine.detect(frame)
                labels = []
                unknown_scores: list[float] = []
                owner_visible = False
                now = time.monotonic()
                for face in faces:
                    feature = engine.embedding(frame, face)
                    similarity = max_owner_similarity(feature, owner)
                    label = "OWNER" if similarity >= threshold else "UNKNOWN"
                    labels.append((face, label, similarity))
                    if label == "OWNER":
                        owner_visible = True
                    else:
                        unknown_scores.append(similarity)
                if owner_visible:
                    owner_streak += 1
                    last_owner_seen = now
                else:
                    owner_streak = 0
                    if now - last_owner_seen >= away_seconds:
                        owner_is_away = True
                streak = streak + 1 if unknown_scores else 0
                if streak >= confirm_frames and now - last_event >= cooldown:
                    evidence = frame.copy()
                    for face, label, score in labels:
                        x, y, w, h = map(int, face[:4])
                        color = (0, 255, 0) if label == "OWNER" else (0, 0, 255)
                        cv2.rectangle(evidence, (x, y), (x + w, y + h), color, 2)
                        cv2.putText(evidence, f"{label} {score:.2f}", (x, max(20, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                    try:
                        write_unknown_event(evidence, len(faces), max(unknown_scores), save_snapshot)
                    except Exception:
                        # An evidence/logging problem must never terminate the
                        # long-running camera monitor.
                        logging.exception("记录陌生人事件失败；监控将继续运行")
                    else:
                        pending_events += 1
                        latest_unknown_time = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
                    last_event = now
                    streak = 0
                if owner_is_away and owner_streak >= 3:
                    logging.info("检测到本人返桌：离桌期间陌生人事件=%d", pending_events)
                    show_return_summary(pending_events, latest_unknown_time)
                    pending_events = 0
                    owner_is_away = False
            if not headless:
                display = frame.copy()
                for face, label, score in labels:
                    x, y, w, h = map(int, face[:4])
                    color = (0, 255, 0) if label == "OWNER" else (0, 0, 255)
                    cv2.rectangle(display, (x, y), (x + w, y + h), color, 2)
                    cv2.putText(display, f"{label} {score:.2f}", (x, max(20, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                cv2.putText(display, "Monitoring - q to quit", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                cv2.imshow("Local Face Monitor", display)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        logging.info("收到停止信号")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        logging.info("监控已停止，摄像头已释放")
    return 0


def cmd_doctor(camera: int, download_models: bool) -> int:
    ensure_dirs()
    if download_models:
        ensure_models()
    checks = {
        "OpenCV": cv2.__version__,
        "YuNet API": hasattr(cv2, "FaceDetectorYN"),
        "SFace API": hasattr(cv2, "FaceRecognizerSF"),
        "YuNet model": YUNET_FILE.exists(),
        "SFace model": SFACE_FILE.exists(),
        "Owner profile": OWNER_PROFILE.exists(),
    }
    cap = cv2.VideoCapture(camera, cv2.CAP_DSHOW)
    checks["Camera"] = bool(cap.isOpened() and cap.read()[0])
    cap.release()
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    essential = checks["YuNet API"] and checks["SFace API"] and checks["Camera"]
    return 0 if essential else 1


def cmd_status() -> int:
    event_count = 0
    last_event = None
    if JSONL_LOG.exists():
        lines = [line for line in JSONL_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
        event_count = len(lines)
        if lines:
            last_event = json.loads(lines[-1]).get("timestamp")
    status = {
        "owner_registered": OWNER_PROFILE.exists(),
        "event_count": event_count,
        "last_event": last_event,
        "log": str(CSV_LOG),
        "snapshots": str(SNAPSHOT_DIR),
    }
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="本地本人/陌生人人脸监控")
    sub = parser.add_subparsers(dest="command", required=True)
    doctor = sub.add_parser("doctor", help="检查环境和摄像头")
    doctor.add_argument("--camera", type=int, default=0)
    doctor.add_argument("--download-models", action="store_true")
    register = sub.add_parser("register", help="从摄像头注册本人")
    register.add_argument("name", choices=["owner"], help="固定为 owner")
    register.add_argument("--camera", type=int, default=0)
    register.add_argument("--samples", type=int, default=60)
    add_owner_image = sub.add_parser("add-owner-image", help="从一张确认误报的图片追加本人姿态模板")
    add_owner_image.add_argument("image", type=Path)
    monitor = sub.add_parser("monitor", help="启动陌生人监控")
    monitor.add_argument("--camera", type=int, default=0)
    monitor.add_argument("--threshold", type=float, default=0.32)
    monitor.add_argument("--confirm-frames", type=int, default=5)
    monitor.add_argument("--cooldown", type=float, default=30.0)
    monitor.add_argument("--process-every", type=int, default=3)
    monitor.add_argument("--away-seconds", type=float, default=15.0, help="连续未见本人多少秒后判定离桌")
    monitor.add_argument("--headless", action="store_true")
    monitor.add_argument("--no-snapshot", action="store_true")
    sub.add_parser("status", help="查看注册与事件状态")
    return parser


def main() -> int:
    configure_logging()
    args = build_parser().parse_args()
    try:
        if args.command == "doctor":
            return cmd_doctor(args.camera, args.download_models)
        if args.command == "register":
            return cmd_register(args.camera, args.samples)
        if args.command == "add-owner-image":
            return cmd_add_owner_image(args.image)
        if args.command == "monitor":
            return cmd_monitor(args.camera, args.threshold, args.confirm_frames, args.cooldown, args.headless, not args.no_snapshot, args.process_every, args.away_seconds)
        return cmd_status()
    except Exception as exc:
        logging.exception("运行失败：%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
