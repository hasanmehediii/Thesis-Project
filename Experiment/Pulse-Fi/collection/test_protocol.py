"""Checks for signed-byte corruption, invalid records and cross-boot timing."""
import json
import unittest
from protocol import QualityAudit, parse_csi


def wire(seq=0, time_us=1000, boot="1234abcd", payload="80ff007f", length=4, invalid=1):
    return f"CSI_V1,{boot},{seq},{time_us},4294967295,fc:e8:c0:7b:f2:1d,6,0,20,1,0,0,-45,-96,{length},{invalid},2,{payload}"


class ProtocolTests(unittest.TestCase):
    def test_signed_endpoints_and_invalid_mask_preserved(self):
        row = parse_csi(wire())
        self.assertEqual(json.loads(row["csi_i8_json"]), [-128, -1, 0, 127])
        self.assertEqual(row["first_word_invalid"], 1)
        self.assertEqual(row["rx_hw_timestamp_us"], 2**32-1)

    def test_reject_truncated_hex(self):
        with self.assertRaises(ValueError): parse_csi(wire(payload="80ff00"))

    def test_reject_odd_length_and_bad_flag(self):
        for line in [wire(length=3, payload="80ff00"), wire(invalid=2)]:
            with self.subTest(line=line), self.assertRaises(ValueError): parse_csi(line)

    def test_reject_malicious_payload_and_extra_fields(self):
        for line in [wire(payload="__import__('os')"), wire()+",unexpected", wire(payload="80ff 007f")]:
            with self.subTest(line=line), self.assertRaises(ValueError): parse_csi(line)

    def test_reboot_does_not_bridge_time_or_sequence(self):
        audit = QualityAudit()
        for line in [wire(0, 1000000), wire(1, 1012500), wire(0, 500, "aaaaaaaa"), wire(1, 13000, "aaaaaaaa")]:
            audit.add(parse_csi(line))
        summary = audit.summary()
        self.assertEqual(summary["record_sequence_gaps"], 0)
        self.assertEqual(summary["max_gap_ms"], 12.5)
        self.assertEqual(set(summary["observed_csi_rate_hz_per_boot"].values()), {80.0})

    def test_loss_and_backwards_timestamp_are_reported(self):
        audit = QualityAudit()
        for line in [wire(0, 1000), wire(3, 38500), wire(3, 38000)]: audit.add(parse_csi(line))
        summary = audit.summary()
        self.assertEqual(summary["record_sequence_gaps"], 2)
        self.assertEqual(summary["nonmonotonic_timestamps"], 1)
        self.assertEqual(summary["sequence_regressions_or_duplicates"], 1)


if __name__ == "__main__":
    unittest.main()
