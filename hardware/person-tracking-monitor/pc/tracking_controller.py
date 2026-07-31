"""Pure tracking math for mapping a face center to safe pan/tilt commands."""

from __future__ import annotations

from dataclasses import dataclass


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class AxisConfig:
    minimum: float
    maximum: float
    gain: float
    max_speed_deg_s: float
    invert: bool = False


class PanTiltController:
    def __init__(
        self,
        pan: AxisConfig | None = None,
        tilt: AxisConfig | None = None,
        deadband: float = 0.08,
        pan_center: float = 90.0,
        tilt_center: float = 90.0,
    ) -> None:
        self.pan_cfg = pan or AxisConfig(20.0, 160.0, 22.0, 55.0)
        self.tilt_cfg = tilt or AxisConfig(35.0, 135.0, 18.0, 45.0, invert=True)
        self.deadband = deadband
        self.pan_angle = clamp(pan_center, self.pan_cfg.minimum, self.pan_cfg.maximum)
        self.tilt_angle = clamp(tilt_center, self.tilt_cfg.minimum, self.tilt_cfg.maximum)

    def _step_axis(self, angle: float, error: float, dt: float, cfg: AxisConfig) -> float:
        if abs(error) <= self.deadband:
            return angle
        direction = -1.0 if cfg.invert else 1.0
        requested_delta = direction * cfg.gain * error
        max_delta = max(0.0, cfg.max_speed_deg_s * dt)
        delta = clamp(requested_delta, -max_delta, max_delta)
        return clamp(angle + delta, cfg.minimum, cfg.maximum)

    def update(self, face_center_x: float, face_center_y: float, frame_width: int, frame_height: int, dt: float) -> tuple[float, float]:
        if frame_width <= 0 or frame_height <= 0 or dt < 0:
            raise ValueError("invalid frame size or dt")
        error_x = (face_center_x - frame_width / 2.0) / (frame_width / 2.0)
        error_y = (face_center_y - frame_height / 2.0) / (frame_height / 2.0)
        self.pan_angle = self._step_axis(self.pan_angle, error_x, dt, self.pan_cfg)
        self.tilt_angle = self._step_axis(self.tilt_angle, error_y, dt, self.tilt_cfg)
        return round(self.pan_angle, 2), round(self.tilt_angle, 2)

    def center(self) -> tuple[float, float]:
        self.pan_angle = clamp(90.0, self.pan_cfg.minimum, self.pan_cfg.maximum)
        self.tilt_angle = clamp(90.0, self.tilt_cfg.minimum, self.tilt_cfg.maximum)
        return self.pan_angle, self.tilt_angle
