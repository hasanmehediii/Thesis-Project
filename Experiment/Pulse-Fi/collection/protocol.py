"""Original parser and timing audit for our CSI_V1 serial records."""
import json
import re
import statistics
from collections import Counter

WIRE_KEYS = [
    "boot_id", "rx_callback_seq", "device_time_us", "rx_hw_timestamp_us", "source_mac",
    "channel", "secondary_channel", "bandwidth_mhz", "sig_mode", "mcs", "stbc",
    "rssi_dbm", "noise_floor_dbm", "csi_len_bytes", "first_word_invalid", "frame_type",
]
CSV_FIELDS = ["schema_version", "session_id", *WIRE_KEYS,
              "host_monotonic_ns", "host_utc", "csi_i8_json"]


def parse_csi(line):
    parts = line.strip().split(",")
    if len(parts) != 18 or parts[0] != "CSI_V1":
        raise ValueError("wrong CSI_V1 field count/prefix")
    row = dict(zip(WIRE_KEYS, parts[1:17], strict=True))
    if not re.fullmatch(r"[0-9a-fA-F]{8}", row["boot_id"]):
        raise ValueError("invalid boot ID")
    if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", row["source_mac"]):
        raise ValueError("invalid source MAC")
    row["source_mac"] = row["source_mac"].lower()
    row["boot_id"] = row["boot_id"].lower()
    for key in WIRE_KEYS:
        if key not in ("boot_id", "source_mac"):
            row[key] = int(row[key])
    for key in ("rx_callback_seq", "rx_hw_timestamp_us"):
        if not 0 <= row[key] < 2**32:
            raise ValueError(f"invalid {key}")
    if not 0 <= row["device_time_us"] < 2**63:
        raise ValueError("invalid device timestamp")
    if not (1 <= row["channel"] <= 14 and row["secondary_channel"] in (0, 1, 2)
            and row["bandwidth_mhz"] in (20, 40) and row["sig_mode"] in (0, 1, 3)
            and 0 <= row["mcs"] <= 127 and 0 <= row["stbc"] <= 3
            and row["frame_type"] in (-1, 0, 1, 2, 3)):
        raise ValueError("invalid radio metadata")
    if any(not -128 <= row[k] <= 127 for k in ("rssi_dbm", "noise_floor_dbm")):
        raise ValueError("invalid radio level")
    length = row["csi_len_bytes"]
    if not 2 <= length <= 256 or length % 2:
        raise ValueError("invalid CSI length")
    if row["first_word_invalid"] not in (0, 1) or (row["first_word_invalid"] and length < 4):
        raise ValueError("invalid first_word_invalid flag")
    if not re.fullmatch(r"[0-9a-fA-F]{" + str(length * 2) + "}", parts[17]):
        raise ValueError("CSI hex length/content mismatch")
    values = [v if v < 128 else v - 256 for v in bytes.fromhex(parts[17])]
    row["schema_version"] = 1
    row["csi_i8_json"] = json.dumps(values, separators=(",", ":"))
    return row


def parse_device_json(line, prefix):
    record = json.loads(line.removeprefix(prefix).strip())
    if not isinstance(record, dict):
        raise ValueError("device metadata must be an object")
    return record


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    low = int(index)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


class QualityAudit:
    def __init__(self):
        self.count = 0
        self.last = {}
        self.ranges = {}
        self.intervals_ms = []
        self.sequence_gaps = 0
        self.nonmonotonic = 0
        self.sequence_regressions = 0
        self.profiles = Counter()
        self.frames = Counter()
        self.latest_stats = {}

    def add(self, row):
        self.count += 1
        boot, time_us, seq = row["boot_id"], row["device_time_us"], row["rx_callback_seq"]
        if boot in self.last:
            previous_time, previous_seq = self.last[boot]
            delta = time_us - previous_time
            if delta > 0:
                self.intervals_ms.append(delta / 1000)
            else:
                self.nonmonotonic += 1
            if seq > previous_seq:
                self.sequence_gaps += seq - previous_seq - 1
            else:
                self.sequence_regressions += 1
        self.last[boot] = time_us, seq
        if boot not in self.ranges:
            self.ranges[boot] = [time_us, time_us, 0]
        self.ranges[boot][1] = time_us
        self.ranges[boot][2] += 1
        self.profiles[str((row["csi_len_bytes"], row["sig_mode"], row["bandwidth_mhz"],
                           row["channel"], row["frame_type"]))] += 1
        self.frames[str(row["frame_type"])] += 1

    def summary(self):
        rates = {}
        for boot, (first, last, count) in self.ranges.items():
            rates[boot] = ((count - 1) * 1_000_000 / (last - first)
                           if count > 1 and last > first else None)
        median = statistics.median(self.intervals_ms) if self.intervals_ms else None
        return {
            "valid_csi_rows": self.count,
            "boot_ids": list(self.ranges),
            "observed_csi_rate_hz_per_boot": rates,
            "interarrival_median_ms": median,
            "interarrival_p95_ms": percentile(self.intervals_ms, .95),
            "relative_jitter_p95_ms": percentile(
                [abs(v - median) for v in self.intervals_ms], .95) if median is not None else None,
            "max_gap_ms": max(self.intervals_ms, default=None),
            "gaps_over_50ms": sum(v > 50 for v in self.intervals_ms),
            "record_sequence_gaps": self.sequence_gaps,
            "sequence_regressions_or_duplicates": self.sequence_regressions,
            "nonmonotonic_timestamps": self.nonmonotonic,
            "profiles_len_sigmode_bw_channel_frame": dict(self.profiles),
            "frame_type_counts": dict(self.frames),
            "latest_device_counters": self.latest_stats,
            "rate_note": "All captured AP-source frames, including beacons/retries; not TX packet loss or verified probe rate.",
        }
