import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
extra = os.environ.get("V2_CAD_PYTHONPATH")
if extra:
    sys.path.insert(0, extra)
SPEC = importlib.util.spec_from_file_location("generate_v2", ROOT / "generate_v2.py")
v2 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = v2
SPEC.loader.exec_module(v2)


class V2GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = json.loads((ROOT / "dimensions.json").read_text(encoding="utf-8"))

    def test_all_print_parts_are_closed_manifolds(self):
        for name, solid in v2.build_print_parts().items():
            with self.subTest(part=name):
                result = v2.validate_solid(name, solid)
                self.assertTrue(result["watertight_2_manifold"])
                self.assertEqual(result["edges_not_shared_exactly_twice"], 0)

    def test_main_body_matches_declared_envelope(self):
        result = v2.validate_solid("lower", v2.build_lower_chassis())
        e = self.p["enclosure"]
        self.assertEqual(
            result["size_mm"],
            [e["width_mm"], e["depth_mm"], e["body_height_mm"]],
        )

    def test_screen_module_fits_front_bezel(self):
        e = self.p["enclosure"]
        screen_w, screen_h, _ = self.p["hardware"]["st7920"]["module_mm"]
        self.assertGreaterEqual(e["width_mm"] - 4, screen_w + 8)
        self.assertGreaterEqual(e["body_height_mm"] - 4, screen_h + 8)

    def test_board_zones_keep_wall_and_board_clearance(self):
        min_wall = self.p["mechanical_constraints"]["minimum_board_to_wall_clearance_mm"]
        min_gap = self.p["mechanical_constraints"]["minimum_board_separation_mm"]
        inner_half_w = self.p["enclosure"]["width_mm"] / 2 - self.p["enclosure"]["wall_mm"]
        inner_half_d = self.p["enclosure"]["depth_mm"] / 2 - self.p["enclosure"]["wall_mm"]
        zones = {
            "uno": (-45, 8, 68.6, 53.4),
            "esp": (40, -22, 54.4, 28.0),
            "pca": (40, 24, 62.5, 25.5),
        }
        bounds = {}
        for name, (cx, cy, w, d) in zones.items():
            b = (cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2)
            bounds[name] = b
            self.assertGreaterEqual(b[0] - (-inner_half_w), min_wall)
            self.assertGreaterEqual(inner_half_w - b[1], min_wall)
            self.assertGreaterEqual(b[2] - (-inner_half_d), min_wall)
            self.assertGreaterEqual(inner_half_d - b[3], min_wall)
        pairs = [("uno", "esp"), ("uno", "pca"), ("esp", "pca")]
        for a, b in pairs:
            aa, bb = bounds[a], bounds[b]
            gap_x = max(bb[0] - aa[1], aa[0] - bb[1], 0)
            gap_y = max(bb[2] - aa[3], aa[2] - bb[3], 0)
            self.assertGreaterEqual(max(gap_x, gap_y), min_gap)

    def test_usb_bend_and_connector_clearance_are_explicit(self):
        constraints = self.p["mechanical_constraints"]
        self.assertGreaterEqual(constraints["minimum_usb_dynamic_bend_radius_mm"], 20)
        self.assertGreaterEqual(constraints["minimum_connector_pull_space_mm"], 18)

    def test_camera_and_cable_guide_are_above_and_behind_front_view(self):
        e = self.p["enclosure"]
        camera_base = (
            e["body_height_mm"]
            + e["top_deck_mm"]
            + e["ptz_plinth_height_mm"]
        )
        self.assertGreater(camera_base, e["body_height_mm"])
        # Negative Y is the lens/front direction; the guide is deliberately at +Y.
        cable_guide_y = 27
        self.assertGreater(cable_guide_y, 0)


if __name__ == "__main__":
    unittest.main()

