import sys
import unittest
from pathlib import Path

import numpy as np


PC_DIR = Path(__file__).resolve().parents[1] / "pc"
if str(PC_DIR) not in sys.path:
    sys.path.insert(0, str(PC_DIR))

from owner_multiview_enrollment import (  # noqa: E402
    STAGES,
    candidate_allowed,
    normalize_feature,
    sharpness_score,
    stage_for_elapsed,
)


class EnrollmentCoreTests(unittest.TestCase):
    def test_stage_selection_covers_first_and_last(self):
        self.assertEqual(stage_for_elapsed(0.0, 20.0), (0, STAGES[0]))
        self.assertEqual(stage_for_elapsed(19.99, 20.0), (6, STAGES[-1]))

    def test_normalize_feature_has_unit_norm(self):
        result = normalize_feature(np.array([3.0, 4.0], dtype=np.float32))
        self.assertAlmostEqual(float(np.linalg.norm(result)), 1.0, places=6)

    def test_identity_gate_rejects_unknown(self):
        owner = np.array([[1.0, 0.0]], dtype=np.float32)
        allowed, identity, _ = candidate_allowed(
            np.array([0.0, 1.0]),
            owner,
            [],
            identity_threshold=0.32,
            duplicate_threshold=0.985,
        )
        self.assertFalse(allowed)
        self.assertAlmostEqual(identity, 0.0)

    def test_duplicate_gate_rejects_near_copy(self):
        owner = np.array([[1.0, 0.0]], dtype=np.float32)
        allowed, _, duplicate = candidate_allowed(
            np.array([1.0, 0.0]),
            owner,
            [],
            identity_threshold=0.32,
            duplicate_threshold=0.985,
        )
        self.assertFalse(allowed)
        self.assertAlmostEqual(duplicate, 1.0)

    def test_sharpness_rejects_flat_image(self):
        flat = np.zeros((80, 80, 3), dtype=np.uint8)
        self.assertEqual(sharpness_score(flat), 0.0)


if __name__ == "__main__":
    unittest.main()
