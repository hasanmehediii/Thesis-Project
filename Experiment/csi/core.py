"""Shared parsing, windowing and processing for training AND live inference."""

import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import butter, sosfilt, sosfilt_zi

# LLTF HT20 order: 0..31, -32..-1. Keep -26..-1 and +2..+26.
# Always omit +1 as it overlaps the potentially invalid first four bytes.
# DC, guard bins and invalid bytes are never imputed into model features.
BINS = np.array(list(range(2, 27)) + list(range(38, 64)))
FEATURES = ["amplitude_mean", "amplitude_std", "temporal_std_mean",
            "temporal_std_max", "temporal_range_mean", "difference_mean",
            "difference_std", "motion_rms", "relative_motion",
            "rssi_mean", "rssi_std"]


@dataclass(frozen=True)
class Config:
    sample_rate: float = 50.0
    window_seconds: float = 2.0
    cutoff_hz: float = 8.0
    median_size: int = 3
    min_fraction: float = 0.8
    max_gap_seconds: float = 0.15
    channel: int = 6

    def __post_init__(self):
        values = (self.sample_rate, self.window_seconds, self.cutoff_hz,
                  self.min_fraction, self.max_gap_seconds)
        if not all(np.isfinite(values)):
            raise ValueError("Configuration must contain finite numbers")
        if self.sample_rate <= 0 or self.window_seconds <= 0:
            raise ValueError("Sample rate and window duration must be positive")
        if not 0 < self.cutoff_hz < self.sample_rate / 2:
            raise ValueError("Cutoff must be positive and below half the sample rate")
        if self.median_size not in (1, 3, 5):
            raise ValueError("Median size must be 1, 3 or 5")
        if not 0 < self.min_fraction <= 1 or self.max_gap_seconds <= 0:
            raise ValueError("Invalid window quality thresholds")
        if not 1 <= self.channel <= 14 or self.points < 10:
            raise ValueError("Invalid channel or too few samples per window")
        if abs(self.points - self.sample_rate * self.window_seconds) > 1e-6:
            raise ValueError("sample_rate * window_seconds must be an integer")

    @property
    def points(self):
        return round(self.sample_rate * self.window_seconds)

    def to_dict(self):
        return asdict(self)


@dataclass
class Packet:
    rx_id: int
    time_us: int
    rssi: int
    channel: int
    dropped: int
    raw: np.ndarray

    @property
    def amplitude(self):
        # Promote before squaring: int8 arithmetic would overflow.
        values = self.raw.astype(np.float64)
        return np.hypot(values[0::2], values[1::2])[BINS]


def parse_line(line):
    """Return None for logs; raise ValueError for malformed CSI records.

    Also accepts the old guide's single host timestamp prefix.
    """
    line = line.strip()
    if not line.startswith("CSI,"):
        prefix, sep, remainder = line.partition(",")
        if not sep or not remainder.startswith("CSI,"):
            return None
        try:
            if not np.isfinite(float(prefix)):
                return None
        except ValueError:
            return None
        line = remainder
    try:
        fields = next(csv.reader([line], strict=True))
        if len(fields) != 9:
            raise ValueError("Expected 9 firmware CSV fields")
        rx_id, timestamp, rssi, channel, length, invalid, dropped = map(int, fields[1:8])
        raw = json.loads(fields[8])
        if (length != 128 or not isinstance(raw, list) or len(raw) != length
                or any(type(v) is not int or not -128 <= v <= 127 for v in raw)):
            raise ValueError("Expected 128 signed integer LLTF bytes")
        if (rx_id < 1 or timestamp < 0 or dropped < 0 or invalid not in (0, 1)
                or not -127 <= rssi <= 0 or not 1 <= channel <= 14):
            raise ValueError("Invalid CSI metadata")
        return Packet(rx_id, timestamp, rssi, channel, dropped, np.array(raw, dtype=np.int8))
    except (csv.Error, TypeError, json.JSONDecodeError, OverflowError) as exc:
        raise ValueError(f"Malformed CSI: {exc}") from exc


class WindowStream:
    """Non-overlapping receiver-time windows; never bridge a reset/channel change."""

    def __init__(self, config):
        self.config = config
        self.stats = Counter()
        self.clear()

    def clear(self):
        self.origin = None
        self.index = 0
        self.pending = []
        self.previous = None

    def push(self, packet):
        if packet.channel != self.config.channel:
            self.stats["wrong_channel"] += 1
            self.clear()
            return None
        if self.previous is not None:
            old = self.previous
            if packet.time_us <= old.time_us or packet.rx_id <= old.rx_id or packet.dropped < old.dropped:
                self.stats["resets_or_reordering"] += 1
                self.clear()
        self.previous = packet
        if self.origin is None:
            self.origin = packet.time_us / 1e6
        t = packet.time_us / 1e6
        index = int(np.floor((t - self.origin + 1e-9) / self.config.window_seconds))
        result = None
        if index > self.index:
            result = (self.origin + self.index * self.config.window_seconds, self.pending)
            self.stats["missing_windows"] += index - self.index - 1
            self.index = index
            self.pending = []
        self.pending.append(packet)
        return result


def process_window(start, packets, config):
    """Reject poor windows; resample, despike and low-pass each completed window.

    No future window or fitted dataset statistic is used. Live inference waits
    for the same completed window, so the median's lookahead is available there.
    """
    if len(packets) < np.ceil(config.min_fraction * config.points):
        raise ValueError("too_few_packets")
    t = np.array([p.time_us / 1e6 - start for p in packets])
    if np.any(np.diff(t) <= 0):
        raise ValueError("non_monotonic_time")
    if any(p.channel != config.channel for p in packets):
        raise ValueError("wrong_channel")
    if packets[-1].dropped != packets[0].dropped:
        raise ValueError("receiver_drops")
    gaps = np.diff(np.r_[0, t, config.window_seconds])
    if np.max(gaps) > config.max_gap_seconds + 1e-9:
        raise ValueError("long_gap")
    if t[0] < -1e-6 or t[-1] >= config.window_seconds:
        raise ValueError("outside_window")
    amplitudes = np.stack([p.amplitude for p in packets])
    grid = np.arange(config.points) / config.sample_rate
    uniform = np.column_stack([np.interp(grid, t, column) for column in amplitudes.T])
    # Nearest boundary extension is bounded by the gap check above.
    despiked = median_filter(uniform, size=(config.median_size, 1), mode="nearest")
    sos = butter(4, config.cutoff_hz, fs=config.sample_rate, output="sos")
    zi = sosfilt_zi(sos)[:, :, None] * despiked[0][None, None, :]
    cleaned, _ = sosfilt(sos, despiked, axis=0, zi=zi)
    rssi = np.interp(grid, t, [p.rssi for p in packets])
    centered = cleaned - cleaned.mean(axis=0)
    differences = np.diff(cleaned, axis=0)
    temporal_std = cleaned.std(axis=0)
    motion = np.sqrt(np.mean(centered ** 2))
    values = [cleaned.mean(), cleaned.std(), temporal_std.mean(), temporal_std.max(),
              np.ptp(cleaned, axis=0).mean(), np.abs(differences).mean(), differences.std(),
              motion, motion / max(float(cleaned.mean()), 1e-6), rssi.mean(), rssi.std()]
    if not np.isfinite(values).all():
        raise ValueError("non_finite_features")
    return dict(zip(FEATURES, map(float, values))), grid + start, uniform, cleaned


def read_recording(path, config):
    """Return accepted window features/arrays and quality counts for a raw file."""
    stream = WindowStream(config)
    stats = Counter()
    windows = []
    with open(path, encoding="utf-8", errors="replace") as source:
        for line in source:
            stats["lines"] += 1
            try:
                packet = parse_line(line)
            except ValueError:
                stats["malformed_csi"] += 1
                continue
            if packet is None:
                stats["log_lines"] += 1
                continue
            stats["valid_packets"] += 1
            completed = stream.push(packet)
            if completed is not None:
                try:
                    windows.append(process_window(*completed, config))
                    stats["accepted_windows"] += 1
                except ValueError as exc:
                    stats[f"rejected_{exc}"] += 1
    stats.update(stream.stats)
    stats["trailing_packets_not_used"] = len(stream.pending)
    return windows, dict(stats)
