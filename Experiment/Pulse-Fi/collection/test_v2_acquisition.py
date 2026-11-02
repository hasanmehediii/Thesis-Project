"""Replay acquisition-epoch, serial-fragment and sampling failures seen in collection."""
import csv
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import capture
from protocol import LineAssembler, QualityAudit, assess_quality, measurement_profile, parse_csi
from test_capture import FakePort
from test_protocol import wire
import test_quality


def wire_v2(sequence=0, time_us=1000, epoch=1):
    parts = wire(sequence, time_us, payload="0102"*64, length=128).split(",")
    return ",".join(["CSI_V2", parts[1], str(epoch), *parts[2:17], "11", "0", parts[17]])


class V2Checks(unittest.TestCase):
    def test_decode_v2_and_legacy_v1(self):
        row = parse_csi(wire_v2(epoch=7))
        self.assertEqual((row["schema_version"], row["acquisition_epoch"], row["phy_rate"], row["aggregation"]), (2,7,11,0))
        self.assertTrue(measurement_profile(row))
        legacy = parse_csi(wire())
        self.assertEqual(legacy["schema_version"], 1)
        self.assertIsNone(legacy["acquisition_epoch"])

    def test_invalid_v2_metadata_rejected(self):
        for index,value in [(2,"0"),(2,str(2**32)),(18,"32"),(19,"2")]:
            fields=wire_v2().split(",")
            fields[index]=value
            with self.subTest(index=index,value=value), self.assertRaises(ValueError):
                parse_csi(",".join(fields))

    def test_serial_fragments_reassemble_without_corruption(self):
        framer=LineAssembler()
        payload=(wire_v2()+"\n").encode()
        found=[]
        for chunk in (payload[:9],payload[9:150],payload[150:]):
            lines,dropped=framer.feed(chunk)
            self.assertEqual(dropped,0)
            found.extend(lines)
        self.assertEqual(found,[payload])

    def test_overlong_frame_is_bounded_and_following_valid_line_survives(self):
        framer=LineAssembler(maximum=8)
        self.assertEqual(framer.feed(b"123456789"),([],1))
        self.assertLessEqual(len(framer.pending),8)
        self.assertEqual(framer.feed(b"discard\nok\n"),([b"ok\n"],0))

    def test_recovery_epoch_breaks_continuity_even_without_a_large_gap(self):
        audit=QualityAudit()
        for seq,time,epoch in [(0,1000,1),(1,13500,1),(2,26000,2),(3,38500,2)]:
            audit.add(parse_csi(wire_v2(seq,time,epoch)))
        report=audit.summary()
        self.assertEqual(report["acquisition_epochs_per_boot"],{"1234abcd":[1,2]})
        self.assertAlmostEqual(report["longest_measurement_contiguous_seconds_50ms"],.0125)
        summary=test_quality.QualityChecks().good()
        summary["acquisition_epochs_per_boot"]={"1234abcd":[1,2]}
        self.assertFalse(assess_quality(summary,60)["passed"])

    def test_beacons_and_aggregated_frames_cannot_extend_measurement_health(self):
        for changes in ({"frame_type":0},{"aggregation":1},{"csi_len_bytes":256}):
            row=parse_csi(wire_v2())
            row.update(changes)
            self.assertFalse(measurement_profile(row))

    def test_sparse_capture_and_missing_counters_fail_closed(self):
        summary=test_quality.QualityChecks().good()
        summary["measurement_profiles"][0]["observed_rate_hz"]=40.
        self.assertFalse(assess_quality(summary,60)["passed"])
        summary=test_quality.QualityChecks().good()
        summary["device_counter_deltas_per_boot"]={"1234abcd":{}}
        self.assertFalse(assess_quality(summary,60)["passed"])
        summary=test_quality.QualityChecks().good()
        summary["latest_device_counters"]["1234abcd"]["firmware"]="0.3.0"
        self.assertFalse(assess_quality(summary,60)["passed"])

    def test_capture_preserves_split_wire_and_epoch_event(self):
        event=b'EVENT_V1 {"type":"acquisition_epoch","boot_id":"1234abcd","epoch":2}\n'
        row=(wire_v2(epoch=2)+"\n").encode()
        chunks=[event[:8],event[8:],row[:30],row[30:]]
        port=FakePort(chunks)
        with tempfile.TemporaryDirectory(prefix="pulsefi-split-wire-") as temporary:
            args=SimpleNamespace(output=Path(temporary),condition="bench",subject=None,distance=.825,
                notes="SIMULATED V2",port="FAKE",baud=921600,duration=.05)
            with patch("serial.Serial",return_value=port):
                self.assertEqual(capture.capture(args),0)
            folder=next(Path(temporary).iterdir())
            self.assertEqual((folder/"serial.log").read_bytes(),b"".join(chunks))
            with (folder/"raw.csv").open(newline="") as source:
                rows=list(csv.DictReader(source))
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["acquisition_epoch"],"2")
            summary=json.loads((folder/"capture_summary.json").read_text())
            self.assertEqual(summary["device_event_records"],1)
            self.assertEqual(summary["malformed_records"],0)

    def test_full_v2_capture_passes_required_gate(self):
        lines=[]
        for sequence in range(4800):
            parts=wire_v2(sequence,1_000_000+sequence*12500).split(",")
            parts[10]="0"  # New default: legacy OFDM, not HT.
            lines.append((",".join(parts)+"\n").encode())
            if sequence in (80,4700):
                stats={"boot_id":"1234abcd","firmware":"0.4.0","target_probe_rate_hz":80,
                    "configured_channel":6,"phy_policy":"legacy_ofdm_only","ampdu_enabled":False,
                    "11b_disabled":True,"queue_drops":0,"reconnects":0,"written":sequence+1,
                    "csi_reconfigurations":1,"csi_recovery_attempts":0,"acquisition_epoch":1}
                lines.append(("STATS_V1 "+json.dumps(stats)+"\n").encode())
        class TimedPort:
            def __init__(self): self.now=0.; self.lines=iter(lines); self.closed=False
            def open(self): pass
            def close(self): self.closed=True
            def read_until(self,*args,**kwargs):
                self.now+=.0125
                return next(self.lines,b"")
        port=TimedPort()
        with tempfile.TemporaryDirectory(prefix="pulsefi-good-v2-") as temporary:
            args=SimpleNamespace(output=Path(temporary),condition="bench",subject=None,distance=.825,
                notes="SIMULATED 60s",port="FAKE",baud=921600,duration=60,require_quality=True)
            with patch("serial.Serial",return_value=port), patch.object(capture.time,"monotonic",side_effect=lambda:port.now), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(capture.capture(args),0)
            summary=json.loads(next(Path(temporary).glob("*/capture_summary.json")).read_text())
            self.assertTrue(summary["quality_gate"]["passed"],summary["quality_gate"])
            self.assertGreater(summary["valid_csi_rows"],4700)
            self.assertTrue(port.closed)


if __name__=="__main__":
    unittest.main()
