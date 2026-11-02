"""Prevent short/fragmented captures from being presented as successful trials."""
import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import capture
from protocol import QualityAudit, assess_quality, parse_csi
from test_capture import FakePort
from test_protocol import wire
from tx_monitor import TxMonitor


class QualityChecks(unittest.TestCase):
    def good(self):
        return {"stop_reason": "duration_complete", "valid_csi_rows": 4800,
            "boot_ids": ["1234abcd"], "csi_span_seconds_per_boot": {"1234abcd": 59.98},
            "longest_contiguous_seconds_50ms_same_profile": 45.,
            "longest_measurement_contiguous_seconds_50ms": 45.,
            "measurement_profiles": [{"boot_id": "1234abcd", "epoch": 1, "rows": 4800, "sig_mode": 0, "channel": 6,
                "span_seconds": 59.98, "observed_rate_hz": 80.}],
            "acquisition_epochs_per_boot": {"1234abcd": [1]},
            "latest_device_counters": {"1234abcd": {"firmware": "0.4.0", "target_probe_rate_hz": 80,
                "11b_disabled": True, "configured_channel": 6, "phy_policy": "legacy_ofdm_only", "ampdu_enabled": False}},
            "device_counter_deltas_per_boot": {"1234abcd": {"queue_drops": 0, "reconnects": 0}},
            "malformed_records": 0, "record_sequence_gaps": 0,
            "sequence_regressions_or_duplicates": 0, "nonmonotonic_timestamps": 0}

    def test_complete_trial_passes_and_short_or_fragmented_trial_fails(self):
        self.assertTrue(assess_quality(self.good(), 60)["passed"])
        for key, value in [("csi_span_seconds_per_boot", {"1234abcd": 32.67}),
                           ("longest_measurement_contiguous_seconds_50ms", 21.),
                           ("boot_ids", ["1234abcd", "abcd1234"]), ("csi_stall_reports", 1)]:
            summary = self.good()
            summary[key] = value
            self.assertFalse(assess_quality(summary, 60)["passed"], key)

    def test_counter_deltas_do_not_mistake_historical_drops_for_current_drops(self):
        audit = QualityAudit()
        audit.record_stats({"boot_id": "1234abcd", "queue_drops": 7, "reconnects": 2})
        audit.record_stats({"boot_id": "1234abcd", "queue_drops": 7, "reconnects": 2})
        summary = self.good()
        summary["device_counter_deltas_per_boot"] = audit.summary()["device_counter_deltas_per_boot"]
        self.assertTrue(assess_quality(summary, 60)["passed"])
        audit.record_stats({"boot_id": "1234abcd", "queue_drops": 8, "reconnects": 2})
        summary["device_counter_deltas_per_boot"] = audit.summary()["device_counter_deltas_per_boot"]
        self.assertFalse(assess_quality(summary, 60)["passed"])

    def test_continuity_never_crosses_large_gap_or_changed_profile(self):
        audit = QualityAudit()
        for sequence, timestamp in enumerate([0, 12500, 25000, 100000, 112500]):
            audit.add(parse_csi(wire(sequence, timestamp)))
        changed = parse_csi(wire(5, 125000))
        changed["sig_mode"] = 0
        audit.add(changed)
        self.assertAlmostEqual(audit.summary()["longest_contiguous_seconds_50ms_same_profile"], .025)

    def test_tx_errors_and_missing_stats_reject_the_gate(self):
        tx = {"stats_records": 2, "first_stats": {"tx": {"sent": 100, "send_errors": 0, "skipped_deadlines": 0}},
              "latest_stats": {"tx": {"sent": 4800, "send_errors": 0, "skipped_deadlines": 0,
                "firmware": "0.4.0", "peer_active": True, "11b_disabled": True,
                "target_hz": 80, "channel": 6, "phy_policy": "legacy_ofdm_only", "ampdu_enabled": False}}}
        self.assertTrue(assess_quality(self.good(), 60, tx=tx)["passed"])
        bad = copy.deepcopy(tx)
        bad["latest_stats"]["tx"]["skipped_deadlines"] = 1
        self.assertFalse(assess_quality(self.good(), 60, tx=bad)["passed"])
        self.assertFalse(assess_quality(self.good(), 60, tx={"stats_records": 0})["passed"])
        bad=copy.deepcopy(tx)
        bad["latest_stats"]["tx"]["target_hz"]=100
        self.assertFalse(assess_quality(self.good(),60,tx=bad)["passed"])

    def test_capture_returns_failure_for_incomplete_coverage_when_gate_required(self):
        port = FakePort([(wire(0, 1000)+"\n").encode(), (wire(1, 13500)+"\n").encode()])
        with tempfile.TemporaryDirectory(prefix="pulsefi-gate-") as temporary:
            args = SimpleNamespace(output=Path(temporary), condition="bench", subject=None,
                distance=.825, notes="SIMULATED", port="FAKE", baud=921600, duration=.05, require_quality=True)
            with patch("serial.Serial", return_value=port):
                self.assertEqual(capture.capture(args), 3)
            summary = json.loads(next(Path(temporary).glob("*/capture_summary.json")).read_text())
            self.assertFalse(summary["quality_gate"]["passed"])
            self.assertTrue(next(Path(temporary).glob("*/raw.csv")).exists())

    def test_tx_monitor_preserves_bytes_and_handles_malformed_records(self):
        lines = [b'TX_STATS_V1 {"boot_', b'id":"abcd1234","sent":10}\n',
                 b'TX_STATS_V1 not-json\n',
                 b'TX_STATS_V1 {"boot_id":"abcd1234","sent":90}\n']
        with tempfile.TemporaryDirectory(prefix="pulsefi-tx-test-") as temporary:
            monitor = TxMonitor("FAKE_TX", Path(temporary))
            class Port:
                def read_until(self, *args, **kwargs):
                    if not lines:
                        monitor.stop_event.set()
                        return b""
                    return lines.pop(0)
            expected = b"".join(lines)
            monitor.port = Port()
            monitor._read()
            self.assertIsNone(monitor.error)
            self.assertEqual(monitor.stats_records, 2)
            self.assertEqual(monitor.malformed, 1)
            self.assertEqual((Path(temporary)/"tx_serial.log").read_bytes(), expected)
            with (Path(temporary)/"tx_stats.csv").open(newline="") as source:
                self.assertEqual(len(list(csv.DictReader(source))), 2)


    def test_tx_open_failure_closes_both_ports_and_retains_failure_summary(self):
        import serial
        rx, tx = FakePort([]), FakePort([])
        def busy():
            raise serial.SerialException("TX port busy")
        tx.open = busy
        with tempfile.TemporaryDirectory(prefix="pulsefi-tx-open-failure-") as temporary:
            args = SimpleNamespace(output=Path(temporary), condition="bench", subject=None,
                distance=.825, notes="SIMULATED", port="FAKE_RX", tx_port="FAKE_TX", baud=921600, duration=.05)
            with patch("serial.Serial", side_effect=[rx, tx]):
                self.assertEqual(capture.capture(args), 2)
            self.assertTrue(rx.closed)
            self.assertTrue(tx.closed)
            summary = json.loads(next(Path(temporary).glob("*/capture_summary.json")).read_text())
            self.assertEqual(summary["stop_reason"], "capture_error")
            self.assertIn("TX port busy", summary["error"])


if __name__ == "__main__":
    unittest.main()
