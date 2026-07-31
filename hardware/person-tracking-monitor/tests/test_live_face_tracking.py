import sys
import unittest
from pathlib import Path

import numpy as np


PC_DIR = Path(__file__).resolve().parents[1] / "pc"
if str(PC_DIR) not in sys.path:
    sys.path.insert(0, str(PC_DIR))

from live_face_tracking import (  # noqa: E402
    OwnerGate,
    VisitorEventState,
    format_display_message,
    map_face_to_source,
    open_display_link,
)


class FaceCoordinateMappingTests(unittest.TestCase):
    SOURCE_SHAPE = (480, 640, 3)

    def test_normal_path_does_not_change_bbox(self):
        face = np.array([100.0, 50.0, 80.0, 40.0, 0.9])
        mapped = map_face_to_source(face, self.SOURCE_SHAPE, "none")
        np.testing.assert_allclose(mapped[:4], [100.0, 50.0, 80.0, 40.0])

    def test_clockwise_bbox_maps_back_to_source(self):
        # Source [100, 50, 80, 40] becomes [390, 100, 40, 80] after CW.
        rotated_face = np.array([390.0, 100.0, 40.0, 80.0, 0.9])
        mapped = map_face_to_source(rotated_face, self.SOURCE_SHAPE, "cw")
        np.testing.assert_allclose(mapped[:4], [100.0, 50.0, 80.0, 40.0])

    def test_counterclockwise_bbox_maps_back_to_source(self):
        # Source [100, 50, 80, 40] becomes [50, 460, 40, 80] after CCW.
        rotated_face = np.array([50.0, 460.0, 40.0, 80.0, 0.9])
        mapped = map_face_to_source(rotated_face, self.SOURCE_SHAPE, "ccw")
        np.testing.assert_allclose(mapped[:4], [100.0, 50.0, 80.0, 40.0])


class OwnerGateTests(unittest.TestCase):
    def test_single_hit_never_drives(self):
        gate = OwnerGate(confirm_frames=2, lost_timeout=0.6)
        self.assertFalse(gate.observe(True, 1.0))
        self.assertFalse(gate.observe(False, 1.1))
        self.assertFalse(gate.confirmed)

    def test_confirmed_owner_survives_brief_miss_then_expires(self):
        gate = OwnerGate(confirm_frames=2, lost_timeout=0.6)
        self.assertFalse(gate.observe(True, 1.0))
        self.assertTrue(gate.observe(True, 1.1))
        self.assertTrue(gate.observe(False, 1.5))
        self.assertFalse(gate.observe(False, 1.71))


class VisitorEventStateTests(unittest.TestCase):
    def test_unknown_requires_confirmation_and_respects_cooldown(self):
        state = VisitorEventState(2, 30.0, 15.0, last_owner_seen=0.0)
        self.assertFalse(state.observe(False, True, 1.0)[0])
        self.assertTrue(state.observe(False, True, 1.1)[0])
        self.assertFalse(state.observe(False, True, 1.2)[0])
        self.assertFalse(state.observe(False, True, 1.3)[0])

    def test_return_summary_contains_successful_events(self):
        state = VisitorEventState(2, 30.0, 15.0, last_owner_seen=0.0)
        state.observe(False, False, 16.0)
        state.event_written("2026-07-31 13:10:00")
        self.assertIsNone(state.observe(True, False, 16.1)[1])
        self.assertIsNone(state.observe(True, False, 16.2)[1])
        self.assertEqual(
            state.observe(True, False, 16.3)[1],
            (1, "2026-07-31 13:10:00"),
        )


class DisplayLinkTests(unittest.TestCase):
    def test_display_protocol_is_bounded_and_newline_terminated(self):
        payload = format_display_message(
            7,
            "OWNER",
            160.4,
            -5,
            True,
            False,
        )
        self.assertEqual(payload, b"V1|7|OWNER|160|0|1|0\n")

    def test_bad_display_port_degrades_to_none(self):
        def failing_factory(*args, **kwargs):
            raise OSError("port unavailable")

        self.assertIsNone(
            open_display_link("COM404", serial_factory=failing_factory)
        )


if __name__ == "__main__":
    unittest.main()
