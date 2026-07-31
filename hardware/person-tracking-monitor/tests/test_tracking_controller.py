import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pc"))

from tracking_controller import AxisConfig, PanTiltController


class TrackingControllerTests(unittest.TestCase):
    def test_deadband_keeps_center_still(self):
        controller = PanTiltController(deadband=0.1)
        self.assertEqual(controller.update(330, 245, 640, 480, 0.1), (90.0, 90.0))

    def test_face_right_moves_pan_right(self):
        controller = PanTiltController()
        pan, _ = controller.update(600, 240, 640, 480, 0.1)
        self.assertGreater(pan, 90.0)

    def test_tilt_is_inverted_for_screen_coordinates(self):
        controller = PanTiltController()
        _, tilt = controller.update(320, 420, 640, 480, 0.1)
        self.assertLess(tilt, 90.0)

    def test_speed_limit(self):
        controller = PanTiltController(pan=AxisConfig(20, 160, 100, 10))
        pan, _ = controller.update(640, 240, 640, 480, 0.2)
        self.assertEqual(pan, 92.0)

    def test_mechanical_limits(self):
        controller = PanTiltController(pan=AxisConfig(80, 100, 200, 1000))
        for _ in range(10):
            pan, _ = controller.update(640, 240, 640, 480, 1.0)
        self.assertEqual(pan, 100.0)

    def test_invalid_frame_rejected(self):
        with self.assertRaises(ValueError):
            PanTiltController().update(0, 0, 0, 480, 0.1)


if __name__ == "__main__":
    unittest.main()
