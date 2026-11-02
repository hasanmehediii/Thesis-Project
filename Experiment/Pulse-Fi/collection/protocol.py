"""Original V1/V2 CSI parsers, bounded serial framing and transport audit."""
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
              "acquisition_epoch", "phy_rate", "aggregation",
              "host_monotonic_ns", "host_utc", "csi_i8_json"]


def parse_csi(line):
    parts = line.strip().split(",")
    schema, epoch, rate, aggregation = 1, None, None, None
    if parts[0] == "CSI_V2":
        if len(parts) != 21:
            raise ValueError("wrong CSI_V2 field count")
        epoch, rate, aggregation = int(parts[2]), int(parts[18]), int(parts[19])
        if not (0 < epoch < 2**32 and 0 <= rate <= 31 and aggregation in (0, 1)):
            raise ValueError("invalid CSI_V2 epoch/rate/aggregation")
        schema = 2
        parts = ["CSI_V1", parts[1], *parts[3:18], parts[20]]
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
    row.update(schema_version=schema, acquisition_epoch=epoch, phy_rate=rate, aggregation=aggregation)
    row["csi_i8_json"] = json.dumps(values, separators=(",", ":"))
    return row


def parse_device_json(line, prefix):
    record = json.loads(line.removeprefix(prefix).strip())
    if not isinstance(record, dict):
        raise ValueError("device metadata must be an object")
    return record


class LineAssembler:
    """Preserve partial reads; bound memory and discard one overlong frame at a time."""
    def __init__(self, maximum=8192):
        self.maximum = maximum
        self.pending = bytearray()
        self.discarding = False

    def feed(self, chunk):
        lines, dropped, offset = [], 0, 0
        while offset < len(chunk):
            newline = chunk.find(b"\n", offset)
            end = len(chunk) if newline < 0 else newline+1
            piece = chunk[offset:end]
            if self.discarding:
                if newline >= 0: self.discarding = False
            elif len(self.pending)+len(piece) > self.maximum:
                self.pending.clear()
                self.discarding = newline < 0
                dropped += 1
            else:
                self.pending.extend(piece)
                if newline >= 0:
                    lines.append(bytes(self.pending))
                    self.pending.clear()
            offset = end
        return lines, dropped


def measurement_profile(row):
    return (row["csi_len_bytes"] == 128 and row["sig_mode"] in (0, 1)
        and row["bandwidth_mhz"] == 20 and row["secondary_channel"] == 0
        and row["stbc"] == 0 and row["frame_type"] == 2 and row.get("aggregation") in (None, 0))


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
        self.first_stats = {}
        self.stats_counts = Counter()
        self.stall_reports = 0
        self.segment_profile = None
        self.segment_start_us = None
        self.segment_last_us = None
        self.longest_contiguous_s = 0.0
        self.epochs = {}
        self.measurements = {}
        self.measurement_profile = None
        self.measurement_first_us = None
        self.measurement_last_us = None
        self.longest_measurement_s = 0.0

    def record_stats(self, stats):
        boot = stats["boot_id"]
        self.first_stats.setdefault(boot, stats.copy())
        self.latest_stats[boot] = stats
        self.stats_counts[boot] += 1
        self.stall_reports += int(stats.get("csi_stalled") is True)

    def add(self, row):
        self.count += 1
        boot, time_us, seq = row["boot_id"], row["device_time_us"], row["rx_callback_seq"]
        epoch = row.get("acquisition_epoch")
        if epoch is not None: self.epochs.setdefault(boot, set()).add(epoch)
        profile = (boot, epoch, row["source_mac"], row["channel"], row["secondary_channel"],
                   row["bandwidth_mhz"], row["sig_mode"], row["stbc"], row["csi_len_bytes"], row["frame_type"], row.get("aggregation"))
        if measurement_profile(row):
            if (profile != self.measurement_profile or self.measurement_last_us is None
                    or not 0 < time_us-self.measurement_last_us <= 50_000):
                self.measurement_profile, self.measurement_first_us = profile, time_us
            self.measurement_last_us = time_us
            self.longest_measurement_s = max(self.longest_measurement_s, (time_us-self.measurement_first_us)/1e6)
            if profile not in self.measurements: self.measurements[profile] = [time_us, time_us, 0]
            self.measurements[profile][1] = time_us
            self.measurements[profile][2] += 1
        if (profile != self.segment_profile or self.segment_last_us is None
                or not 0 < time_us - self.segment_last_us <= 50_000):
            self.segment_profile, self.segment_start_us = profile, time_us
        self.segment_last_us = time_us
        self.longest_contiguous_s = max(self.longest_contiguous_s, (time_us-self.segment_start_us)/1e6)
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
        spans = {}
        for boot, (first, last, count) in self.ranges.items():
            spans[boot] = (last-first)/1e6
            rates[boot] = ((count - 1) * 1_000_000 / (last - first)
                           if count > 1 and last > first else None)
        median = statistics.median(self.intervals_ms) if self.intervals_ms else None
        measurements = [{"boot_id": p[0], "epoch": p[1], "channel": p[3], "sig_mode": p[6], "rows": n,
            "span_seconds": (last-first)/1e6,
            "observed_rate_hz": (n-1)*1e6/(last-first) if last>first else 0.0}
            for p, (first,last,n) in self.measurements.items()]
        return {
            "valid_csi_rows": self.count,
            "boot_ids": list(self.ranges),
            "observed_csi_rate_hz_per_boot": rates,
            "csi_span_seconds_per_boot": spans,
            "longest_contiguous_seconds_50ms_same_profile": self.longest_contiguous_s,
            "longest_measurement_contiguous_seconds_50ms": self.longest_measurement_s,
            "measurement_profiles": measurements,
            "acquisition_epochs_per_boot": {b: sorted(values) for b,values in self.epochs.items()},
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
            "first_device_counters": self.first_stats,
            "device_counter_deltas_per_boot": {
                boot: {key: latest[key]-self.first_stats[boot][key]
                       for key in latest if key in self.first_stats.get(boot, {})
                       and isinstance(latest[key], int) and not isinstance(latest[key], bool)
                       and isinstance(self.first_stats[boot][key], int) and not isinstance(self.first_stats[boot][key], bool)}
                for boot, latest in self.latest_stats.items() if self.stats_counts[boot] >= 2},
            "csi_stall_reports": self.stall_reports,
            "rate_note": "All captured AP-source frames, including beacons/retries; not TX packet loss or verified probe rate.",
        }


def assess_quality(summary, requested_seconds, minimum_continuous_seconds=40.0, tx=None, expected_firmware="0.4.0"):
    """Provisional transport gate; never asserts physiological signal validity."""
    required = min(minimum_continuous_seconds, requested_seconds*.8)
    reasons = []
    if summary.get("stop_reason") != "duration_complete": reasons.append("capture did not complete")
    if summary.get("valid_csi_rows", 0) < 2: reasons.append("insufficient CSI records")
    if len(summary.get("boot_ids", [])) != 1: reasons.append("expected exactly one RX boot")
    spans = summary.get("csi_span_seconds_per_boot", {})
    if max(spans.values(), default=0) < .95*requested_seconds: reasons.append("CSI covers less than 95% of requested time")
    if summary.get("longest_measurement_contiguous_seconds_50ms", 0) < required:
        reasons.append(f"no same-profile continuous segment of {required:g}s at the 50 ms gap limit")
    if any(len(epochs) > 1 for epochs in summary.get("acquisition_epochs_per_boot", {}).values()):
        reasons.append("acquisition epoch changed during capture")
    if any(len(summary.get("acquisition_epochs_per_boot", {}).get(boot, [])) != 1 for boot in summary.get("boot_ids", [])):
        reasons.append("acquisition epoch is missing or ambiguous")
    for key in ("malformed_records", "record_sequence_gaps", "sequence_regressions_or_duplicates",
                "nonmonotonic_timestamps", "csi_stall_reports"):
        if summary.get(key, 0): reasons.append(key)
    deltas = summary.get("device_counter_deltas_per_boot", {})
    if not deltas: reasons.append("insufficient RX counter snapshots")
    snapshots = summary.get("latest_device_counters", {})
    if set(snapshots) != set(summary.get("boot_ids", [])):
        reasons.append("RX counter boots differ from CSI boots")
    for snapshot in snapshots.values():
        if snapshot.get("firmware") != expected_firmware: reasons.append("RX firmware version is missing or mismatched")
        if snapshot.get("last_csi_config_error", 0): reasons.append("RX CSI configuration error")
        if snapshot.get("11b_disabled") is not True: reasons.append("RX 11b-disable policy is not confirmed")
    for values in deltas.values():
        for key in ("queue_drops", "reconnects"):
            if key not in values: reasons.append(f"missing RX counter: {key}")
        for key in ("queue_drops", "reconnects", "serial_write_errors", "tx_restarts",
                    "csi_reconfigurations", "csi_recovery_attempts", "csi_recovery_failures"):
            if values.get(key, 0) != 0: reasons.append(f"RX counter changed: {key}")
    profiles = summary.get("measurement_profiles", [])
    primary = max(profiles, key=lambda p:p["rows"], default={})
    for snapshot in snapshots.values():
        if snapshot.get("phy_policy") not in ("legacy_ofdm_only", "ofdm_ht_mixed"):
            reasons.append("RX PHY policy is missing or invalid")
        elif snapshot["phy_policy"] == "legacy_ofdm_only" and primary.get("sig_mode") != 0:
            reasons.append("observed measurement PHY differs from configured OFDM-only policy")
        if type(snapshot.get("ampdu_enabled")) is not bool:
            reasons.append("RX aggregation policy is missing")
        if type(snapshot.get("configured_channel")) is not int or snapshot["configured_channel"] != primary.get("channel"):
            reasons.append("observed measurement channel differs from RX configuration")
    if primary.get("span_seconds", 0) < .95*requested_seconds:
        reasons.append("measurement-profile CSI covers less than 95% of requested time")
    target_rates = [s.get("target_probe_rate_hz") for s in snapshots.values()]
    if (not target_rates or any(type(rate) is not int or not 20 <= rate <= 200 for rate in target_rates)
            or len(set(target_rates)) != 1):
        reasons.append("RX nominal probe rate is missing or inconsistent")
    elif primary.get("observed_rate_hz", 0) < .9*target_rates[0]:
        reasons.append("measurement-profile CSI rate is below 90% of the nominal rate")
    if tx is not None:
        if tx.get("error"): reasons.append("TX diagnostic capture error")
        if tx.get("stats_records", 0) < 2: reasons.append("insufficient TX_STATS_V1 records")
        if tx.get("malformed_records", 0): reasons.append("malformed TX diagnostic records")
        if len(tx.get("latest_stats", {})) != 1: reasons.append("expected exactly one TX boot")
        for boot, latest in tx.get("latest_stats", {}).items():
            first = tx.get("first_stats", {}).get(boot, {})
            if latest.get("firmware") != expected_firmware: reasons.append("TX firmware version is missing or mismatched")
            if latest.get("peer_active") is not True: reasons.append("TX peer is not active")
            if latest.get("11b_disabled") is not True: reasons.append("TX 11b-disable policy is not confirmed")
            if snapshots:
                rx = next(iter(snapshots.values()))
                for tx_key, rx_key in (("target_hz", "target_probe_rate_hz"), ("channel", "configured_channel"),
                                       ("phy_policy", "phy_policy"), ("ampdu_enabled", "ampdu_enabled")):
                    if tx_key not in latest or latest[tx_key] != rx.get(rx_key):
                        reasons.append(f"TX/RX configuration mismatch: {tx_key}")
            for key in ("sent", "send_errors", "skipped_deadlines"):
                if type(first.get(key)) is not int or type(latest.get(key)) is not int:
                    reasons.append(f"missing or invalid TX counter: {key}")
            if type(first.get("sent")) is int and type(latest.get("sent")) is int and latest["sent"] <= first["sent"]:
                reasons.append("TX sent counter did not advance")
            for key in ("send_errors", "skipped_deadlines"):
                if key in first and key in latest and latest[key] != first[key]:
                    reasons.append(f"TX counter changed: {key}")
    return {"passed": not reasons, "reasons": reasons, "required_continuous_seconds": required,
            "gap_limit_ms": 50, "scope": "provisional transport quality, not validated heartbeat quality"}
