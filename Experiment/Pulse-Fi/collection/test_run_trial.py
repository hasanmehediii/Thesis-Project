"""Verify manual references stay separate and incomplete trials get no labels."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_trial


class TrialTests(unittest.TestCase):
    def run_simulation(self, condition, readings=(), reason="duration_complete", result=0):
        temporary = tempfile.TemporaryDirectory(prefix="pulsefi-trial-test-")
        self.addCleanup(temporary.cleanup)
        output = Path(temporary.name)

        def fake_capture(args):
            self.assertEqual(args.duration, 60)
            self.assertEqual(args.distance, 0.825)
            self.assertEqual(args.condition, condition)
            session = args.output / "simulated_session"
            session.mkdir(parents=True)
            (session / "raw.csv").write_text("SIMULATED,csi\n", encoding="utf-8")
            (session / "session.json").write_text('{"label_status":"unlabeled"}', encoding="utf-8")
            (session / "capture_summary.json").write_text(json.dumps({"stop_reason": reason}), encoding="utf-8")
            return result

        with patch.object(run_trial.capture, "capture", side_effect=fake_capture), \
             patch("builtins.input", side_effect=readings) as prompt, \
             contextlib.redirect_stdout(io.StringIO()):
            code = run_trial.main(["--condition", condition, "--trial", "1", "--countdown", "0",
                                   "--output", str(output), "--copy-to", str(output / "copies")])
        return code, next(output.glob("*/simulated_session")), prompt

    def test_actual_bpm_named_copy_preserves_original_and_reprompts_bad_input(self):
        code, session, prompt = self.run_simulation("seated_still", ["typo", "nan", "78"])
        self.assertEqual(code, 0)
        self.assertEqual(prompt.call_count, 3)
        reference = json.loads((session / "manual_reference.json").read_text())
        self.assertEqual(reference["heart_rate_bpm"], 78)
        self.assertEqual(reference["label_status"], "manual_trial_reference_not_synchronized")
        self.assertEqual((session / "seated_still_trial01_78bpm.csv").read_bytes(),
                         (session / "raw.csv").read_bytes())
        self.assertEqual((session.parent.parent / "copies/seated_still_trial01_78bpm.csv").read_bytes(),
                         (session / "raw.csv").read_bytes())
        self.assertEqual(json.loads((session / "session.json").read_text())["label_status"], "unlabeled")

    def test_control_does_not_request_or_assign_bpm(self):
        code, session, prompt = self.run_simulation("empty_link")
        self.assertEqual(code, 0)
        prompt.assert_not_called()
        self.assertIsNone(json.loads((session / "manual_reference.json").read_text())["heart_rate_bpm"])
        self.assertTrue((session / "empty_link_trial01_no_person_between.csv").exists())
        self.assertTrue((session.parent.parent / "copies/empty_link_trial01_no_person_between.csv").exists())

    def test_copy_preserves_different_recordings_with_the_same_label(self):
        with tempfile.TemporaryDirectory(prefix="pulsefi-copy-test-") as temporary:
            root = Path(temporary)
            first = root / "session_one/seated_still_trial01_83bpm.csv"
            second = root / "session_two" / first.name
            first.parent.mkdir()
            second.parent.mkdir()
            first.write_bytes(b"first simulated recording")
            second.write_bytes(b"second simulated recording")
            target = root / "copies"
            a = run_trial.copy_trial_csv(first, target)
            b = run_trial.copy_trial_csv(second, target)
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_bytes(), first.read_bytes())
            self.assertEqual(b.read_bytes(), second.read_bytes())
            self.assertEqual(run_trial.copy_trial_csv(second, target), b)

    def test_failed_and_interrupted_trials_are_not_labeled(self):
        for reason, result in [("capture_error", 2), ("user_stopped", 0), ("duration_complete", 3)]:
            with self.subTest(reason=reason):
                code, session, prompt = self.run_simulation("seated_still", reason=reason, result=result)
                self.assertEqual(code, result or 2)
                prompt.assert_not_called()
                self.assertFalse((session / "manual_reference.json").exists())
                self.assertFalse((session.parent.parent / "copies").exists())


if __name__ == "__main__":
    unittest.main()
