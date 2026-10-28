"""Plot our capture's raw amplitude, RSSI and timing; no heart-rate estimate."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path, help="session directory containing raw.csv")
    parser.add_argument("--bin", type=int, default=20, help="zero-based raw LLTF coefficient index")
    args = parser.parse_args()
    if args.bin < 0:
        parser.error("--bin must be nonnegative")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with (args.session / "raw.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        parser.error("capture has no CSI records")
    data_rows = [r for r in rows if int(r["frame_type"]) == 2]
    if data_rows:
        rows = data_rows
    def profile(row):
        return tuple(row[k] for k in ("boot_id", "csi_len_bytes", "sig_mode", "bandwidth_mhz", "channel"))
    chosen, _ = Counter(map(profile, rows)).most_common(1)[0]
    rows = [r for r in rows if profile(r) == chosen]
    time_s, amplitude, rssi = [], [], []
    origin = int(rows[0]["device_time_us"])
    previous_time = None
    for row in rows:
        values = json.loads(row["csi_i8_json"])
        if 2 * args.bin + 1 >= len(values) or (int(row["first_word_invalid"]) and args.bin < 2):
            continue
        current = (int(row["device_time_us"]) - origin) / 1_000_000
        if previous_time is not None and (current <= previous_time or current - previous_time > .05):
            time_s.append(float("nan")); amplitude.append(float("nan")); rssi.append(float("nan"))
        time_s.append(current)
        amplitude.append(math.hypot(values[2 * args.bin], values[2 * args.bin + 1]))
        rssi.append(int(row["rssi_dbm"]))
        previous_time = current
    if not time_s:
        parser.error("requested coefficient is absent or invalid; choose a different --bin")
    original_times = [int(r["device_time_us"]) / 1000 for r in rows]
    intervals = [b-a for a, b in zip(original_times, original_times[1:])]
    figure, axes = plt.subplots(3, 1, figsize=(12, 8), constrained_layout=True)
    axes[0].plot(time_s, amplitude, linewidth=.7)
    axes[0].set(ylabel="CSI amplitude (raw units)", xlabel="Receiver time (s)", title=f"Raw coefficient {args.bin}; no filtering or HR inference")
    axes[1].plot(time_s, rssi, linewidth=.7)
    axes[1].set(ylabel="RSSI (dBm)", xlabel="Receiver time (s)")
    axes[2].hist(intervals, bins=60)
    axes[2].set(xlabel="Interarrival time within selected profile (ms)", ylabel="Count")
    figure.suptitle(f"{args.session.name}\nProfile boot/bytes/mode/BW/channel={chosen}; data frames preferred")
    for axis in axes:
        axis.grid(alpha=.2)
    output = args.session / "raw_preview.png"
    figure.savefig(output, dpi=150)
    plt.close(figure)
    print(output)


if __name__ == "__main__":
    main()
