import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("generate_models", ROOT / "generate_models.py")
gm = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = gm
SPEC.loader.exec_module(gm)


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.params = json.loads((ROOT / "enclosure_params.json").read_text(encoding="utf-8"))

    def assert_valid_mesh(self, mesh):
        info = gm.validate(mesh)
        self.assertGreater(info["triangles"], 0)
        self.assertTrue(all(math.isfinite(v) for tri in mesh.triangles for point in tri for v in point))

    def test_electronics_base_matches_outer_envelope(self):
        p = self.params["electronics_case"]
        mesh = gm.build_electronics_base(p)
        self.assert_valid_mesh(mesh)
        self.assertEqual(gm.validate(mesh)["size_mm"], [p["outer_width"], p["outer_depth"], p["base_height"]])

    def test_lid_matches_outer_envelope(self):
        p = self.params["electronics_case"]
        mesh = gm.build_lid(p)
        self.assert_valid_mesh(mesh)
        size = gm.validate(mesh)["size_mm"]
        self.assertEqual(size[0:2], [p["outer_width"], p["outer_depth"]])
        self.assertGreater(size[2], p["lid_thickness"])

    def test_camera_cradle_has_expected_width(self):
        p = self.params["camera_cradle"]
        mesh = gm.build_camera_cradle(p)
        self.assert_valid_mesh(mesh)
        self.assertEqual(gm.validate(mesh)["size_mm"][0], p["plate_width"])

    def test_pan_servo_mount_is_compact_and_has_expected_envelope(self):
        p = self.params["pan_servo_mount"]
        mesh = gm.build_pan_servo_mount(p, self.params["mg90s_reference"])
        self.assert_valid_mesh(mesh)
        size = gm.validate(mesh)["size_mm"]
        self.assertEqual(size[0:2], [p["plate_width"], p["plate_depth"]])
        self.assertLess(size[0], 50)

    def test_all_default_parts_validate(self):
        parts = [
            gm.build_electronics_base(self.params["electronics_case"]),
            gm.build_lid(self.params["electronics_case"]),
            gm.build_camera_cradle(self.params["camera_cradle"]),
            gm.build_pan_servo_mount(
                self.params["pan_servo_mount"], self.params["mg90s_reference"]
            ),
            gm.build_cable_relief(self.params["cable_relief"]),
        ]
        for part in parts:
            with self.subTest(part=part.name):
                self.assert_valid_mesh(part)


if __name__ == "__main__":
    unittest.main()
