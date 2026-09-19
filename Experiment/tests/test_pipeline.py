import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from csi.__main__ import serial_lines
from csi.core import BINS, FEATURES, Config, WindowStream, parse_line, process_window, read_recording
from csi.workflows import (load_model, predict_features, prepare, read_json, split_sessions,
                           synthetic_recordings, train)


def line(index=0, raw=None, **overrides):
    fields = {"rx_id": index + 1, "time_us": index * 20000, "rssi": -45,
              "channel": 6, "length": 128, "invalid": 1, "dropped": 0}
    fields.update(overrides)
    output = io.StringIO()
    csv.writer(output).writerow(["CSI", *fields.values(), json.dumps(raw if raw is not None else [3, 4] * 64)])
    return output.getvalue()


class ParsingTests(unittest.TestCase):
    def test_real_imag_and_invalid_bins(self):
        raw = [3, 4] * 64
        raw[:4] = [-128, 127, -128, 127]
        packet = parse_line(line(raw=raw))
        np.testing.assert_allclose(packet.amplitude, 5)
        self.assertEqual(len(BINS), 51)

    def test_signed_math_does_not_overflow(self):
        packet = parse_line(line(raw=[-128, 127] * 64))
        np.testing.assert_allclose(packet.amplitude, np.hypot(128, 127))

    def test_logs_and_legacy_prefix(self):
        self.assertIsNone(parse_line("I (100) RX: listening"))
        self.assertIsNone(parse_line("type,rx_id,time_us"))
        self.assertEqual(parse_line("1720000000.25," + line()).rx_id, 1)

    def test_malformed_and_wrong_layout(self):
        for value in ("CSI,1,2", line(length=256), line(raw=[300] * 128),
                      line(raw=[True] * 128), line(invalid=2), line(raw=[1.2] * 128)):
            with self.subTest(value=value[:50]), self.assertRaises(ValueError):
                parse_line(value)

    def test_serial_timeout_does_not_split_row(self):
        row = line().encode()
        class Port:
            def __init__(self):
                self.parts = iter([row[:20], b"", row[20:]])
            def read_until(self, *args, **kwargs):
                return next(self.parts)
        iterator = serial_lines(Port())
        self.assertIsNone(next(iterator))
        self.assertIsNone(next(iterator))
        self.assertEqual(next(iterator), row.decode())


class ProcessingTests(unittest.TestCase):
    def test_config_validation(self):
        for kwargs in ({"cutoff_hz": 25}, {"sample_rate": 0}, {"median_size": 2},
                       {"window_seconds": float("nan")}, {"sample_rate": 50.1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Config(**kwargs)

    def test_constant_signal_has_no_filter_startup_motion(self):
        packets = [parse_line(line(i)) for i in range(100)]
        features, _, _, cleaned = process_window(0, packets, Config())
        np.testing.assert_allclose(cleaned, 5, atol=1e-12)
        self.assertLess(features["motion_rms"], 1e-12)

    def test_spike_suppression(self):
        packets = [parse_line(line(i, raw=([60, 80] * 64 if i == 50 else None))) for i in range(100)]
        _, _, raw, cleaned = process_window(0, packets, Config())
        self.assertEqual(raw.max(), 100)
        self.assertLess(cleaned.max(), 5.000001)

    def test_lowpass_reduces_high_frequency(self):
        packets = []
        for i in range(100):
            value = round(40 + 10 * np.sin(2 * np.pi * 18 * i / 50))
            packets.append(parse_line(line(i, raw=[0, value] * 64)))
        _, _, raw, cleaned = process_window(0, packets, Config(median_size=1))
        self.assertLess(cleaned[20:].std(), raw[20:].std() * 0.2)

    def test_sparse_gap_and_drop_rejection(self):
        packets = [parse_line(line(i)) for i in range(100)]
        cases = [(packets[:20], "too_few_packets"),
                 (packets[:40] + packets[50:], "long_gap"),
                 (packets[:-1] + [parse_line(line(99, dropped=2))], "receiver_drops")]
        for values, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                process_window(0, values, Config())

    def test_reset_never_bridges_windows(self):
        stream = WindowStream(Config())
        for i in range(70):
            self.assertIsNone(stream.push(parse_line(line(i))))
        self.assertIsNone(stream.push(parse_line(line(0))))
        self.assertEqual(len(stream.pending), 1)
        self.assertEqual(stream.stats["resets_or_reordering"], 1)

    def test_wrong_channel_clears_pending(self):
        stream = WindowStream(Config())
        stream.push(parse_line(line()))
        stream.push(parse_line(line(1, channel=11)))
        self.assertEqual(stream.pending, [])

    def test_offline_and_live_features_identical(self):
        rows = [line(i) for i in range(201)]
        stream, live = WindowStream(Config()), []
        for row in rows:
            completed = stream.push(parse_line(row))
            if completed:
                live.append(process_window(*completed, Config())[0])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text("".join(rows), encoding="utf-8")
            windows, quality = read_recording(path, Config())
        self.assertEqual([w[0] for w in windows], live)
        self.assertEqual(quality["accepted_windows"], 2)
        self.assertEqual(quality["trailing_packets_not_used"], 1)


class TrainingTests(unittest.TestCase):
    def test_session_split_and_missing_class(self):
        frame = pd.DataFrame([{"recording_id": f"{s}_{label}", "session": str(s), "label": label}
                              for s in range(4) for label in ("empty", "walking") for _ in range(3)])
        train_indices, test_indices = split_sessions(frame, ["3"])
        self.assertFalse(set(frame.iloc[train_indices].session) & set(frame.iloc[test_indices].session))
        self.assertEqual(set(frame.iloc[test_indices].session), {"3"})
        with self.assertRaises(ValueError):
            split_sessions(frame.loc[frame.label == "empty"])

    def test_end_to_end_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            synthetic_recordings(root / "raw")
            frame, quality = prepare(root / "raw", root / "prepared", Config())
            self.assertEqual(len(frame), 48)
            self.assertTrue(all(s["accepted_windows"] == 6 for s in quality.values()))
            with self.assertRaises(FileExistsError):
                prepare(root / "raw", root / "prepared", Config())
            metrics = train(root / "prepared", root / "model", ["demo_session_3"])
            self.assertFalse(set(metrics["train_recordings"]) & set(metrics["test_recordings"]))
            self.assertTrue(metrics["synthetic"])
            bundle, config = load_model(root / "model/model.joblib")
            self.assertEqual(config, Config())
            label, score = predict_features(bundle, frame.iloc[0][FEATURES].to_dict())
            self.assertIn(label, ["empty", "walking", "uncertain"])
            self.assertTrue(0 <= score <= 1)
            stored = read_json(root / "model/metrics.json")
            self.assertEqual(stored["test_sessions"], ["demo_session_3"])
            self.assertTrue((root / "model/confusion_matrix.png").exists())
            with self.assertRaises(FileExistsError):
                synthetic_recordings(root / "raw")


if __name__ == "__main__":
    unittest.main()
