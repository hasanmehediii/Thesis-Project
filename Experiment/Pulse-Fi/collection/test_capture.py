"""Exercise real CSV/session output using a simulated serial transport."""
import csv
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import capture
from test_protocol import wire


class FakePort:
    def __init__(self, lines):
        self.lines = iter(lines)
        self.closed = False

    def open(self):
        pass

    def close(self):
        self.closed = True

    def read_until(self, *args, **kwargs):
        time.sleep(.001)
        return next(self.lines, b"")


class CaptureTests(unittest.TestCase):
    def test_capture_preserves_bytes_logs_corruption_and_keeps_unlabeled(self):
        lines = [b'BOOT_V1 {"role":"receiver","firmware":"0.2.0"}\n',
                 (wire(0, 1000)+"\n").encode(), b"CSI_V1,truncated\n",
                 (wire(1, 13500)+"\n").encode(),
                 b'STATS_V1 {"boot_id":"1234abcd","written":2,"queue_drops":0}\n']
        port = FakePort(lines)
        with tempfile.TemporaryDirectory(prefix="pulsefi-capture-test-") as temporary:
            args = SimpleNamespace(output=Path(temporary), condition="bench", subject=None,
                                   distance=1, notes="SIMULATED transport test, not hardware data",
                                   port="FAKE", baud=921600, duration=.05)
            with patch("serial.Serial", return_value=port):
                result = capture.capture(args)
            session = next(Path(temporary).iterdir())
            summary = json.loads((session / "capture_summary.json").read_text())
            manifest = json.loads((session / "session.json").read_text())
            with (session / "raw.csv").open(newline="", encoding="utf-8") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(result, 0)
            self.assertEqual(len(rows), 2)
            self.assertEqual(json.loads(rows[0]["csi_i8_json"]), [-128, -1, 0, 127])
            self.assertEqual((session / "serial.log").read_bytes(), b"".join(lines))
            self.assertEqual(summary["malformed_records"], 1)
            self.assertEqual(summary["observed_csi_rate_hz_per_boot"]["1234abcd"], 80)
            self.assertEqual(summary["label_status"], "unlabeled")
            self.assertFalse(manifest["reference_available"])
            self.assertTrue(port.closed)

    def test_open_failure_still_writes_a_failure_summary(self):
        import serial
        port = FakePort([])
        with tempfile.TemporaryDirectory(prefix="pulsefi-capture-error-") as temporary:
            args = SimpleNamespace(output=Path(temporary), condition="bench", subject=None,
                                   distance=1, notes="SIMULATED failure", port="FAKE",
                                   baud=921600, duration=.05)
            with patch("serial.Serial", return_value=port), \
                 patch.object(port, "open", side_effect=serial.SerialException("port busy")):
                result = capture.capture(args)
            summary_path = next(Path(temporary).iterdir()) / "capture_summary.json"
            self.assertEqual(result, 2)
            self.assertEqual(json.loads(summary_path.read_text())["stop_reason"], "capture_error")
            self.assertTrue(port.closed)


if __name__ == "__main__":
    unittest.main()
