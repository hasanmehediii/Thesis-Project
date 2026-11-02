"""Signal-based checks for the multi-trial analysis, beyond notebook execution."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "notebooks"))
from trial_analysis import DEFAULT_CONFIG, make_windows, process_trial


def synthetic_trial(reference=92., condition="seated_still"):
    t = np.arange(80*70)/80
    t[t >= 35] += .25
    signal = 30 + np.sin(2*np.pi*1.5*t) + .4*np.sin(2*np.pi*.25*t)
    return {"name": "S1", "condition": condition, "trial_number": 1,
        "session_id": "SIMULATED_not_hardware", "heart_rate_bpm": reference,
        "t": t, "values": np.column_stack([signal, 2*signal, .5*signal]),
        "slots": np.array([2, 20, 50]), "selected_row_indices": np.arange(len(t))}


class TrialAnalysisChecks(unittest.TestCase):
    def test_known_frequency_and_reference_does_not_select_peak(self):
        first = process_trial(synthetic_trial(92.), DEFAULT_CONFIG)
        second = process_trial(synthetic_trial(48.), DEFAULT_CONFIG)
        self.assertEqual(first["record"]["spectral_candidate_bpm"], 90.)
        self.assertEqual(second["record"]["spectral_candidate_bpm"], 90.)
        np.testing.assert_array_equal(first["spectral"]["density"], second["spectral"]["density"])

    def test_large_gap_is_never_interpolated_or_windowed_across(self):
        result = process_trial(synthetic_trial(), DEFAULT_CONFIG)
        self.assertEqual(len(result["segments"]), 2)
        for segment in result["segments"]:
            self.assertLessEqual(float(segment["source_bracket_gap_s"].max()), .05)
            core = segment["t"][segment["edge_valid"]]
            self.assertGreaterEqual(core[0]-segment["t"][0], 5.)
            self.assertGreaterEqual(segment["t"][-1]-core[-1], 5.)
        x, metadata = make_windows([result], 20)
        self.assertGreater(len(x), 0)
        for row in metadata:
            self.assertFalse(row["start_s"] < 35 < row["end_s"])
        np.testing.assert_allclose(x.mean(axis=1), 0, atol=1e-6)
        np.testing.assert_allclose(x.std(axis=1), 1, atol=1e-6)

    def test_controls_keep_missing_bpm_and_no_short_segment_windows(self):
        result = process_trial(synthetic_trial(None, "empty_link"), DEFAULT_CONFIG)
        _, metadata = make_windows([result], 10)
        self.assertTrue(all(r["manual_trial_reference_bpm"] is None and not r["label_synchronized"] for r in metadata))
        x, metadata = make_windows([result], 30)
        self.assertEqual(x.shape, (0, 2400, 3))
        self.assertEqual(metadata, [])


if __name__ == "__main__":
    unittest.main()
