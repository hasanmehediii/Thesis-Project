"""Build and execute our raw-CSI exploration notebook without modifying raw.csv."""
import hashlib
import json
import os
import statistics
import sys
import textwrap
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION_ID = "20261028T152555Z_7fe9ef90"
SESSION = ROOT / "data/raw" / SESSION_ID
READINGS = [89, 84, 90, 93, 91, 87]
NOTEBOOK = ROOT / "notebooks/01_raw_csi_exploration.ipynb"
raw_hash_before = hashlib.sha256((SESSION / "raw.csv").read_bytes()).hexdigest()

# Preserve the initial single-reading report; this user update has its own source.
reference = {
    "session_id": SESSION_ID,
    "readings_bpm": READINGS,
    "reading_count": len(READINGS),
    "sum_bpm": sum(READINGS),
    "arithmetic_mean_bpm": statistics.mean(READINGS),
    "median_bpm": statistics.median(READINGS),
    "sample_standard_deviation_bpm": statistics.stdev(READINGS),
    "minimum_bpm": min(READINGS),
    "maximum_bpm": max(READINGS),
    "source": "User-reported pressure-meter pulse readings supplied in conversation",
    "timing": "User attributes readings to acquisition for this case; exact times and retry-specific alignment were not supplied",
    "reading_order": "Order supplied by the user; no time intervals are implied",
    "reference_synchronized": False,
    "intended_use": "Session-level manual reference mean for exploratory review",
    "not_a_CSI_prediction": True,
}
reference_path = SESSION / "manual_reference_summary.json"
reference_path.write_text(json.dumps(reference, ensure_ascii=False, indent=2), encoding="utf-8")

manifest_path = SESSION / "session.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
if "initial_manual_reference_report" not in manifest:
    manifest["initial_manual_reference_report"] = {
        "bpm": manifest.get("manual_reference_bpm"),
        "note": manifest.get("reference_note"),
        "context_session_id": manifest.get("reference_context_session_id"),
        "original_file": "manual_reference.csv",
    }
manifest.pop("manual_reference_reported_before_this_retry", None)
manifest.pop("reference_context_session_id", None)
manifest.update(
    manual_reference_bpm=reference["arithmetic_mean_bpm"],
    manual_reference_readings_bpm=READINGS,
    manual_reference_reading_count=len(READINGS),
    manual_reference_summary_file=reference_path.name,
    manual_reference_source=reference["source"],
    reference_note=reference["timing"] + ". Session mean only; no synchronized sample/window labels.",
    session_level_reference_available=True,
    reference_synchronized=False,
    label_status="unlabeled",
)
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
experiment_path = SESSION / "experiment_summary.json"
experiment = json.loads(experiment_path.read_text(encoding="utf-8"))
experiment.update(
    manual_reference_bpm=reference["arithmetic_mean_bpm"],
    manual_reference_readings_bpm=READINGS,
    manual_reference_reading_count=len(READINGS),
    manual_reference_timing=reference["timing"],
    manual_reference_summary_file=reference_path.name,
)
experiment_path.write_text(json.dumps(experiment, ensure_ascii=False, indent=2), encoding="utf-8")

cells = []


def md(source):
    cells.append({"cell_type": "markdown", "id": uuid.uuid4().hex[:12],
                  "metadata": {}, "source": textwrap.dedent(source).strip()})


def code(source):
    cells.append({"cell_type": "code", "id": uuid.uuid4().hex[:12],
                  "metadata": {}, "source": textwrap.dedent(source).strip(),
                  "execution_count": None, "outputs": []})


md("""
# Pulse-Fi: ৬০ সেকেন্ডের raw CSI exploration

এই notebook-এ আপনার বসে থাকা অবস্থার recording এবং pressure meter থেকে জানানো ছয়টি pulse reading দেখা হচ্ছে।
**Session-level reference = ছয় reading-এর arithmetic mean**। Mean notebook-এ সরাসরি input values থেকে গণনা হবে।

এখন লক্ষ্য data দেখা ও acquisition-এর বৈশিষ্ট্য বোঝা। Filtering, DC removal, smoothing, resampling, normalization,
outlier removal, FFT/peak detection বা model training এই notebook-এ প্রয়োগ করা হয়নি। Complex bytes থেকে amplitude
গণনা করা হয়েছে কেবল visualization-এর জন্য। Metadata-invalid প্রথম bytes plot-এ missing হিসেবে দেখানো হয়;
মূল CSV এবং অন্য samples অপরিবর্তিত থাকে।
""")
md("""
## চালানোর নিয়ম ও data sources

VS Code/Jupyter-এ project-এর `.venv` Python kernel বেছে **Run All** করুন। Saved notebook-এ plots আগেই execute করা আছে।
নতুন environment হলে project root থেকে `python -m pip install -r requirements-notebook.txt` ব্যবহার করা যায়।
Saved outputs project-এর Python দিয়ে তৈরি; execution method notebook metadata-তে আছে। Jupyter dependencies না থাকলে builder
একই cell bodies চালিয়ে HTML/Markdown ও Matplotlib display output সংরক্ষণ করে; saved cell source সাধারণ Jupyter-এ চালানো যায়।

Input sources: এই session-এর `raw.csv`, `session.json`, `capture_summary.json`, `device_stats.csv` এবং
`manual_reference_summary.json`। শেষের file-এ আপনার দেওয়া নতুন ছয়টি reading আছে। আগের single-reading CSV
প্রথম report-এর historical record হিসেবে রাখা আছে। Failed zero-CSI attempt এবং আগের uncontrolled bench এই analysis-এ মেশানো হয়নি।

Plot-এর coefficient index হলো **raw byte-pair index**, verified physical subcarrier frequency নয়।
""")
code(r'''
from pathlib import Path
import csv, hashlib, html, json, platform, statistics
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
from IPython.display import HTML, Markdown, display
from cycler import cycler

%matplotlib inline

SESSION_ID = "20261028T152555Z_7fe9ef90"
SELECTED_BIN = 20
DISPLAY_BINS = [2, 8, 20, 44, 52, 60]  # Fixed examples, not selected to match BPM.
ZOOM_SECONDS = (0, 5)
NOMINAL_RATE_HZ = 80.0
PROVISIONAL_JITTER_TARGET_MS = 5.0

def find_project_root():
    for base in [Path.cwd(), *Path.cwd().parents]:
        for candidate in (base, base / "Experiment" / "Pulse-Fi"):
            if (candidate / "data" / "raw" / SESSION_ID / "raw.csv").is_file():
                return candidate
    raise FileNotFoundError("Session data not found. Open this notebook within the Pulse-Fi project or set ROOT explicitly.")

ROOT = find_project_root()
SESSION = ROOT / "data" / "raw" / SESSION_ID
FIG_DIR = ROOT / "artifacts" / "figures" / ("raw_exploration_" + SESSION_ID)
FIG_DIR.mkdir(parents=True, exist_ok=True)
SOURCE_HASH = hashlib.sha256((SESSION / "raw.csv").read_bytes()).hexdigest()

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 150, "font.size": 11,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": .18,
    "axes.prop_cycle": cycler(color=["#126A91", "#BB6524", "#32856A", "#8457A2", "#4B5563", "#BD4A56"]),
})

def show_table(headers, records, max_height=380):
    header = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(x))}</td>" for x in row) + "</tr>" for row in records)
    display(HTML(f"""<div style="max-height:{max_height}px;overflow:auto">
    <style>.pulsefi-table{{border-collapse:collapse;font-size:14px}} .pulsefi-table td,.pulsefi-table th{{padding:7px 12px;border-bottom:1px solid #dce1e7;text-align:left}} .pulsefi-table th{{background:#eef3f7;position:sticky;top:0}}</style>
    <table class="pulsefi-table"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>"""))

def finish(fig, name):
    fig.savefig(FIG_DIR / (name + ".png"), dpi=150, bbox_inches="tight")
    plt.show()
    plt.close(fig)

print("Session:", SESSION_ID)
print("Raw source SHA-256:", SOURCE_HASH)
''')
md("""
## ১. Manual pulse readings ও গড়

ছয়টি observation-এর সময় দেওয়া নেই। তাই x-axis-এ reading order ব্যবহার করা হচ্ছে, seconds নয়।
প্রতিটি reading-কে সমান weight দিয়ে arithmetic mean নেওয়া হয়েছে। SD নিচে descriptive sample SD;
এটি independent clinical replicates-এর uncertainty estimate নয়। Mean কেবল এই case-এর session-level manual reference।
""")
code('''
reference = json.loads((SESSION / "manual_reference_summary.json").read_text(encoding="utf-8"))
pulse = np.asarray(reference["readings_bpm"], dtype=float)
pulse_mean = float(pulse.mean())
pulse_sd = float(pulse.std(ddof=1))
assert pulse_mean == statistics.mean(reference["readings_bpm"])

show_table(["Reference summary", "Value"], [
    ["Readings (BPM)", ", ".join(f"{x:g}" for x in pulse)],
    ["Arithmetic calculation", f"{pulse.sum():g} / {len(pulse)} = {pulse_mean:g} BPM"],
    ["Median", f"{np.median(pulse):.1f} BPM"],
    ["Minimum / maximum", f"{pulse.min():g} / {pulse.max():g} BPM"],
    ["Sample SD", f"{pulse_sd:.2f} BPM"],
    ["Per-reading timestamps", "Not supplied; not synchronized to CSI"],
])
fig, ax = plt.subplots(figsize=(10, 3.7), constrained_layout=True)
order = np.arange(1, len(pulse) + 1)
ax.plot(order, pulse, "o-", linewidth=1.5)
ax.axhline(pulse_mean, color="#BB6524", linestyle="--", label=f"Arithmetic mean: {pulse_mean:g} BPM")
for x, y in zip(order, pulse):
    ax.annotate(f"{y:g}", (x, y), xytext=(0, 9), textcoords="offset points", ha="center")
ax.set(xticks=order, xlabel="Reading order as reported (not elapsed time)", ylabel="Manual pulse (BPM)",
       title="Six user-reported pressure-meter pulse readings", ylim=(pulse.min()-3, pulse.max()+4))
ax.legend(loc="lower right")
finish(fig, "01_manual_pulse_readings")
''')
md("""
## ২. Raw CSV load ও format audit

প্রতি row একটি received CSI record। Payload-এর signed bytes imaginary, real ক্রমে আছে।
128 bytes থেকে 64 raw complex slots পাওয়া যায়; সব slot physiological analysis-এ usable ধরে নেওয়া যাবে না।
নিচের validation কোনো row সংশোধন বা বাদ দেয় না।
""")
code('''
manifest = json.loads((SESSION / "session.json").read_text(encoding="utf-8"))
capture_summary = json.loads((SESSION / "capture_summary.json").read_text(encoding="utf-8"))
with (SESSION / "raw.csv").open(newline="", encoding="utf-8") as stream:
    rows = list(csv.DictReader(stream))
payloads = [json.loads(row["csi_i8_json"]) for row in rows]
lengths = np.array([int(row["csi_len_bytes"]) for row in rows])
assert all(len(values) == size for values, size in zip(payloads, lengths))
assert len(set(lengths)) == 1 and lengths[0] % 2 == 0, "Mixed layouts require separate analysis."
raw = np.asarray(payloads, dtype=np.int16)  # Avoid int8 overflow during arithmetic.
assert np.all((raw >= -128) & (raw <= 127))
N, byte_count = raw.shape
K = byte_count // 2
boot_ids = {row["boot_id"] for row in rows}
assert len(boot_ids) == 1, "Analyze separate receiver boots independently."
device_us = np.array([int(row["device_time_us"]) for row in rows], dtype=np.int64)
t = (device_us - device_us[0]) / 1e6
dt_ms = np.diff(device_us) / 1000.0
assert np.all(dt_ms > 0), "Device timestamp reversal must be investigated."
seq = np.array([int(row["rx_callback_seq"]) for row in rows], dtype=np.int64)
record_sequence_gaps = int(np.maximum(np.diff(seq) - 1, 0).sum())
rssi = np.array([int(row["rssi_dbm"]) for row in rows])
noise_floor = np.array([int(row["noise_floor_dbm"]) for row in rows])
first_invalid = np.array([bool(int(row["first_word_invalid"])) for row in rows])
imaginary = raw[:, 0::2].astype(float)
real = raw[:, 1::2].astype(float)
amplitude_original = np.hypot(real, imaginary)
valid_for_display = np.ones((N, K), dtype=bool)
valid_for_display[first_invalid, :2] = False
amplitude = np.where(valid_for_display, amplitude_original, np.nan)

show_table(["Row", "Device time (s)", "Callback seq", "RSSI (dBm)", "Bytes", "First word invalid"],
           [[i, f"{t[i]:.6f}", int(seq[i]), int(rssi[i]), int(lengths[i]), bool(first_invalid[i])] for i in range(3)])
print(f"Loaded {N:,} records, {byte_count} signed bytes/record, {K} raw complex slots. No records removed.")
''')
code('''
observed_rate = (N - 1) / t[-1]
median_dt = float(np.median(dt_ms))
relative_jitter = np.abs(dt_ms - median_dt)
jitter_p95 = float(np.percentile(relative_jitter, 95))
profiles = sorted({(row["channel"], row["bandwidth_mhz"], row["sig_mode"], row["mcs"], row["frame_type"]) for row in rows})
local_start = datetime.fromisoformat(manifest["start_utc"]).astimezone(ZoneInfo("Asia/Dhaka"))
local_end = datetime.fromisoformat(manifest["end_utc"]).astimezone(ZoneInfo("Asia/Dhaka"))
show_table(["Acquisition metric", "Value"], [
    ["Recording in Asia/Dhaka", f"{local_start:%Y-%m-%d %H:%M:%S} to {local_end:%H:%M:%S}"],
    ["Requested / collector elapsed", f"60 s / {capture_summary['elapsed_seconds']:.3f} s"],
    ["CSI records / packet-time span", f"{N:,} / {t[-1]:.3f} s"],
    ["Observed CSI callback rate", f"{observed_rate:.3f} Hz"],
    ["Median / P95 / maximum interarrival", f"{median_dt:.3f} / {np.percentile(dt_ms,95):.3f} / {dt_ms.max():.3f} ms"],
    ["P95 relative jitter", f"{jitter_p95:.3f} ms (provisional target {PROVISIONAL_JITTER_TARGET_MS:g} ms)"],
    ["Record sequence gaps / timestamp reversals", f"{record_sequence_gaps} / {np.count_nonzero(dt_ms<=0)}"],
    ["Malformed records / gaps over 50 ms", f"{capture_summary['malformed_records']} / {np.count_nonzero(dt_ms>50)}"],
    ["Radio profile: channel, BW MHz, mode, MCS, frame type", str(profiles)],
    ["Source MAC / boot ID", f"{rows[0]['source_mac']} / {rows[0]['boot_id']}"],
    ["TX-RX distance", "Not supplied" if manifest['tx_rx_distance_m'] is None else f"{manifest['tx_rx_distance_m']} m"],
])
''')
md("""
## ৩. Sampling ও jitter

80 Hz nominal rate-এর ideal interval 12.5 ms। Average rate কাছাকাছি হলেও প্রতিটি packet সমান ব্যবধানে আসে না।
Relative jitter এখানে `abs(interval − median interval)`। 5 ms target আমাদের প্রাথমিক engineering choice,
paper-derived physiological accuracy criterion নয়। এই plots-এ original receiver timestamps ব্যবহার করা হয়েছে।
""")
code('''
fig, axes = plt.subplots(3, 1, figsize=(12, 8.5), constrained_layout=True)
axes[0].plot(t[1:], dt_ms, linewidth=.55)
axes[0].axhline(1000/NOMINAL_RATE_HZ, color="#BB6524", linestyle="--", label="Nominal interval: 12.5 ms")
axes[0].set(xlabel="Receiver time (s)", ylabel="Interarrival (ms)", title="Original packet timing")
axes[0].legend(loc="upper right")
axes[1].hist(dt_ms, bins=65, color="#126A91", edgecolor="white", linewidth=.25)
axes[1].axvline(median_dt, color="#BB6524", linestyle="--", label=f"Median {median_dt:.2f} ms")
axes[1].axvline(float(np.percentile(dt_ms,95)), color="#8457A2", linestyle=":", label="95th percentile interval")
axes[1].set(xlabel="Interarrival (ms)", ylabel="Count")
axes[1].legend()
axes[2].plot(t[1:], relative_jitter, linewidth=.5, color="#32856A")
axes[2].axhline(PROVISIONAL_JITTER_TARGET_MS, color="#BB6524", linestyle="--", label="Provisional target: 5 ms")
axes[2].set(xlabel="Receiver time (s)", ylabel="Absolute deviation (ms)", title=f"Relative jitter, P95 = {jitter_p95:.2f} ms")
axes[2].legend(loc="upper right")
finish(fig, "02_packet_timing")
''')
md("""
## ৪. Hardware-invalid ও constant-zero slots

`first_word_invalid=1` হলে প্রথম চার byte অর্থাৎ প্রথম দুই complex slot বৈধ signal নয়। Plot-এ সেগুলো
grey/NaN হিসেবে দেখানো হচ্ছে। Original bytes CSV-তে আছে। বাকি slot-এর শূন্য বা পরিবর্তনশীল মান অক্ষত আছে।
সবসময় zero হওয়া slot-এর কারণ জানতে verified LTF/subcarrier mapping লাগবে; এগুলোকে heartbeat বা room-noise finding বলা যাবে না।
""")
code('''
valid_count = valid_for_display.sum(axis=0)
has_values = valid_count > 0
mean_amplitude = np.full(K, np.nan)
std_amplitude = np.full(K, np.nan)
minimum_amplitude = np.full(K, np.nan)
maximum_amplitude = np.full(K, np.nan)
zero_fraction = np.full(K, np.nan)
for k in np.flatnonzero(has_values):
    values = amplitude[valid_for_display[:, k], k]
    mean_amplitude[k] = values.mean()
    std_amplitude[k] = values.std(ddof=0)
    minimum_amplitude[k], maximum_amplitude[k] = values.min(), values.max()
    zero_fraction[k] = np.mean(values == 0)
invalid_bins = np.flatnonzero(~has_values).tolist()
zero_bins = np.flatnonzero(has_values & (zero_fraction == 1)).tolist()
variable_bins = np.flatnonzero(has_values & (std_amplitude > 0)).tolist()
print("Slots invalid for the whole capture:", invalid_bins)
print("Observed all-zero slots:", zero_bins)
print("Slots showing variation:", len(variable_bins), "(not a verified usable-subcarrier count)")
per_bin_table = [[k, f"{100*valid_count[k]/N:.1f}",
                  "n.a." if not has_values[k] else f"{mean_amplitude[k]:.3f}",
                  "n.a." if not has_values[k] else f"{std_amplitude[k]:.3f}",
                  "n.a." if not has_values[k] else f"{100*zero_fraction[k]:.1f}"] for k in range(K)]
show_table(["Raw slot", "Metadata-valid (%)", "Mean amplitude", "Population SD", "Zero values (%)"], per_bin_table)
''')
code('''
cmap = plt.colormaps["viridis"].copy()
cmap.set_bad("#CBD0D6")
fig, ax = plt.subplots(figsize=(12, 5), constrained_layout=True)
image = ax.pcolormesh(t, np.arange(K), np.ma.masked_invalid(amplitude.T),
                      shading="nearest", cmap=cmap, rasterized=True)
fig.colorbar(image, ax=ax, label="Raw CSI amplitude")
ax.set(xlabel="Receiver time (s)", ylabel="Raw complex-slot index", title="All raw amplitude traces on actual packet times")
ax.grid(False)
ax.set_yticks(np.arange(0, K, 8))
finish(fig, "03_raw_amplitude_heatmap")

fig, axes = plt.subplots(2, 1, figsize=(12, 5.5), sharex=True, constrained_layout=True)
axes[0].plot(np.arange(K), mean_amplitude, "o-", markersize=3)
axes[0].set(ylabel="Mean amplitude", title="Descriptive amplitude profile across raw slots")
axes[1].plot(np.arange(K), std_amplitude, "o-", markersize=3, color="#32856A")
axes[1].scatter(zero_bins, np.zeros(len(zero_bins)), marker="s", color="#BB6524", label="Observed all-zero slots", zorder=3)
axes[1].set(xlabel="Raw complex-slot index", ylabel="Population SD")
axes[1].legend()
for ax in axes:
    ax.axvspan(-.5, 1.5, color="#CBD0D6", alpha=.7)
finish(fig, "04_coefficient_profiles")
''')
md("""
## ৫. Real/imaginary components ও amplitude

একটি fixed example slot দেখা হচ্ছে: `SELECTED_BIN=20`। Magnitude-এর সূত্র `sqrt(real² + imaginary²)`।
Component-এ বড় positive/negative পরিবর্তন দেখা গেলেই একই পরিমাণ magnitude পরিবর্তন হবে এমন নয়।
নিচের zoom একই raw samples-এর একটি সময়াংশ; sample interpolate বা smooth করা হয়নি।
""")
code('''
assert SELECTED_BIN in variable_bins
fig, axes = plt.subplots(2, 1, figsize=(12, 6), sharex=True, constrained_layout=True)
axes[0].plot(t, real[:,SELECTED_BIN], linewidth=.45, alpha=.8, label="Real")
axes[0].plot(t, imaginary[:,SELECTED_BIN], linewidth=.45, alpha=.65, label="Imaginary")
axes[0].set(ylabel="Signed coefficient", title=f"Raw components, slot {SELECTED_BIN}")
axes[0].legend(ncol=2)
axes[1].plot(t, amplitude[:,SELECTED_BIN], linewidth=.6)
axes[1].set(xlabel="Receiver time (s)", ylabel="Raw amplitude", title="Magnitude of the same complex coefficient")
finish(fig, "05_complex_components_and_amplitude")

zoom = (t >= ZOOM_SECONDS[0]) & (t <= ZOOM_SECONDS[1])
fig, ax = plt.subplots(figsize=(12, 3.6), constrained_layout=True)
ax.plot(t[zoom], amplitude[zoom,SELECTED_BIN], ".-", markersize=2.5, linewidth=.8)
ax.set(xlabel="Receiver time (s)", ylabel="Raw amplitude", title=f"Unfiltered slot {SELECTED_BIN}, {ZOOM_SECONDS[0]}-{ZOOM_SECONDS[1]} s")
finish(fig, "06_raw_amplitude_zoom")
''')
md("""
## ৬. কয়েকটি fixed raw slot পাশাপাশি

এই examples আগে থেকে নির্ধারিত; reference 89 BPM-এর সঙ্গে মেলে এমন slot খোঁজা হয়নি।
সব panel-এর y-axis একই scale-এ রাখা হয়েছে। সব traces-এ body motion, RF/AGC effects, breathing ও measurement noise মিশে থাকতে পারে;
এই raw plot তাদের কারণ আলাদা করে না।
""")
code('''
assert all(k in variable_bins for k in DISPLAY_BINS)
fig, axes = plt.subplots(3, 2, figsize=(12, 8), sharex=True, sharey=True, constrained_layout=True)
y_max = float(np.nanmax(amplitude[:,DISPLAY_BINS])) * 1.05
for ax, k in zip(axes.flat, DISPLAY_BINS):
    ax.plot(t, amplitude[:,k], linewidth=.5)
    ax.set(title=f"Raw slot {k}", ylim=(0,y_max), xlabel="Receiver time (s)", ylabel="Amplitude")
finish(fig, "07_multiple_raw_slots")
''')
md("""
## ৭. RSSI ও amplitude-এর সম্পর্ক

RSSI মোট received signal strength-এর metadata; CSI amplitude-এর বিকল্প নয়।
Scatter-এর Pearson correlation এই session ও fixed slot-এর descriptive association। Autocorrelated samples-এর
statistical significance বা heartbeat-এর causal evidence এখানে পরীক্ষা করা হচ্ছে না।
""")
code('''
chosen_amplitude = amplitude[:,SELECTED_BIN]
pearson_r = float(np.corrcoef(chosen_amplitude, rssi)[0,1]) if np.std(rssi)>0 else np.nan
fig = plt.figure(figsize=(12, 7), constrained_layout=True)
grid = fig.add_gridspec(2,2)
ax_time = fig.add_subplot(grid[0,:])
ax_hist = fig.add_subplot(grid[1,0])
ax_scatter = fig.add_subplot(grid[1,1])
ax_time.plot(t,rssi,linewidth=.65)
ax_time.set(xlabel="Receiver time (s)",ylabel="RSSI (dBm)",title="Raw RSSI")
ax_hist.hist(rssi,bins=np.arange(rssi.min()-.5,rssi.max()+1.5),color="#32856A",edgecolor="white")
ax_hist.set(xlabel="RSSI (dBm)",ylabel="Count",title="RSSI distribution")
ax_scatter.scatter(rssi,chosen_amplitude,s=8,alpha=.12,rasterized=True)
ax_scatter.set(xlabel="RSSI (dBm)",ylabel=f"Slot {SELECTED_BIN} amplitude",title=f"Descriptive Pearson r = {pearson_r:.3f}")
finish(fig, "08_rssi_and_amplitude")
show_table(["Metric", "Value"], [
    ["RSSI minimum / maximum", f"{rssi.min()} / {rssi.max()} dBm"],
    ["RSSI mean", f"{rssi.mean():.2f} dBm"],
    [f"Slot {SELECTED_BIN} amplitude mean / SD", f"{chosen_amplitude.mean():.3f} / {chosen_amplitude.std(ddof=0):.3f}"],
    [f"Slot {SELECTED_BIN} amplitude range", f"{chosen_amplitude.min():.3f} to {chosen_amplitude.max():.3f}"],
    ["Correlation with RSSI", f"{pearson_r:.3f}"],
])
''')
md("""
## ৮. Distribution ও সময়ভিত্তিক descriptive summary

Histogram/boxplot-এ সব metadata-valid observations রাখা আছে। Boxplot-এর whisker/fliers কোনো sample বাদ দেয় না।
10 s block শুধু বোঝার সুবিধায় summary; এটি training windowing বা denoising নয়। Error bars block-এর within-block
population SD, mean-এর confidence interval নয়।
""")
code('''
fig, axes = plt.subplots(1,2,figsize=(12,4),constrained_layout=True)
axes[0].hist(chosen_amplitude,bins=65,edgecolor="white",linewidth=.25)
axes[0].set(xlabel=f"Raw slot {SELECTED_BIN} amplitude",ylabel="Count",title="Amplitude distribution")
axes[1].boxplot([amplitude[:,k] for k in DISPLAY_BINS],tick_labels=[str(k) for k in DISPLAY_BINS],
                flierprops={"markersize":2,"alpha":.25})
axes[1].set(xlabel="Raw complex-slot index",ylabel="Amplitude",title="Fixed-slot distributions; all samples retained")
finish(fig, "09_amplitude_distributions")

blocks=[]
for left in range(0,60,10):
    keep=(t>=left)&(t<left+10)
    if keep.any():
        blocks.append({"start_s":left,"end_s":left+10,"count":int(keep.sum()),
                       "amplitude_mean":float(chosen_amplitude[keep].mean()),
                       "amplitude_sd":float(chosen_amplitude[keep].std(ddof=0)),
                       "rssi_mean":float(rssi[keep].mean()),"rssi_sd":float(rssi[keep].std(ddof=0))})
show_table(["Time block (s)","Records","Amplitude mean","Amplitude SD","RSSI mean (dBm)"],
           [[f"{b['start_s']}-{b['end_s']}",b['count'],f"{b['amplitude_mean']:.3f}",f"{b['amplitude_sd']:.3f}",f"{b['rssi_mean']:.3f}"] for b in blocks])
fig,axes=plt.subplots(2,1,figsize=(10,5.5),sharex=True,constrained_layout=True)
centres=[(b['start_s']+b['end_s'])/2 for b in blocks]
axes[0].errorbar(centres,[b['amplitude_mean'] for b in blocks],yerr=[b['amplitude_sd'] for b in blocks],fmt="o-",capsize=4)
axes[0].set(ylabel="Amplitude",title=f"10 s summaries, raw slot {SELECTED_BIN}: mean +/- within-block SD")
axes[1].errorbar(centres,[b['rssi_mean'] for b in blocks],yerr=[b['rssi_sd'] for b in blocks],fmt="o-",capsize=4,color="#32856A")
axes[1].set(xlabel="Block centre (s)",ylabel="RSSI (dBm)")
finish(fig, "10_descriptive_time_blocks")
''')
md("""
## ৯. Device counters: একই interval-এ delta

Device counters boot থেকে cumulative। First ও last stats snapshot-এর delta-কে সেই দুই snapshot-এর সময় দিয়ে ভাগ করা হচ্ছে।
এই interval পুরো CSV-এর সময়ের চেয়ে একটু ছোট হতে পারে। UDP datagrams ও CSI callbacks এক-to-one match করা হয়নি;
তাদের count-এর পার্থক্যকে packet-loss percentage বলা যাবে না। Zero queue drop শুধু receiver queue-এর evidence।
""")
code('''
with (SESSION / "device_stats.csv").open(newline="",encoding="utf-8") as stream:
    stats=[json.loads(row["record_json"]) for row in csv.DictReader(stream)]
assert len({row['boot_id'] for row in stats})==1
first_stat,last_stat=stats[0],stats[-1]
stats_seconds=(last_stat['device_time_us']-first_stat['device_time_us'])/1e6
counter_keys=['eligible','enqueued','written','queue_drops','udp_received','reconnects','oversized']
counter_delta={key:last_stat[key]-first_stat[key] for key in counter_keys}
udp_rate=counter_delta['udp_received']/stats_seconds
show_table(["Counter",f"Delta over {stats_seconds:.3f} s"],list(counter_delta.items()))
print(f"UDP receive rate in stats interval: {udp_rate:.3f} Hz")

stat_times=np.array([row['device_time_us'] for row in stats],dtype=float)/1e6
stat_intervals=np.diff(stat_times)
fig,ax=plt.subplots(figsize=(12,3.8),constrained_layout=True)
for key,label in [('udp_received','UDP datagrams'),('eligible','Eligible CSI callbacks')]:
    values=np.array([row[key] for row in stats])
    ax.plot(stat_times[1:]-stat_times[0],np.diff(values)/stat_intervals,"o-",markersize=3,linewidth=1,label=label)
ax.axhline(NOMINAL_RATE_HZ,color="#4B5563",linestyle="--",alpha=.7,label="Nominal 80 Hz")
ax.set(xlabel="Time since first stats snapshot (s)",ylabel="Counter increment / second",title="Transport counters in comparable device-stat intervals")
ax.legend(ncol=3,loc="upper center",bbox_to_anchor=(.5,1.24))
finish(fig, "11_device_counter_rates")
''')
md("""
## ১০. এই recording থেকে যা দেখা যাচ্ছে

নিচের observations সরাসরি উপরের arrays থেকে তৈরি। Raw variation-এর উপস্থিতি, timing ও channel statistics বোঝা যায়।
একটি seated session থেকে heartbeat source আলাদা করা, person-vs-empty পার্থক্য বা HR estimation accuracy যাচাই করা যায় না।
""")
code('''
observations=[
    f"আপনার {len(pulse)}টি manual reading-এর arithmetic mean **{pulse_mean:g} BPM**; range {pulse.min():g}-{pulse.max():g} BPM। Exact reading times অনুপস্থিত।",
    f"CSV-তে **{N:,} records**, observed CSI rate **{observed_rate:.2f} Hz**। Radio profile একই: HT, 20 MHz, channel 6।",
    f"Malformed records **{capture_summary['malformed_records']}**, callback-sequence gaps **{record_sequence_gaps}**, device queue-drop delta **{counter_delta['queue_drops']}** এবং reconnect delta **{counter_delta['reconnects']}**।",
    f"Median interval **{median_dt:.3f} ms**, P95 relative jitter **{jitter_p95:.3f} ms**। এটি provisional {PROVISIONAL_JITTER_TARGET_MS:g} ms target-এর {'ওপরে' if jitter_p95>PROVISIONAL_JITTER_TARGET_MS else 'মধ্যে'}; পরের signal-processing stage-এ timestamp handling জরুরি।",
    f"Metadata-invalid raw slots: **{invalid_bins}**। Observed all-zero slots: **{zero_bins}**। এগুলোকে valid physiological channels ধরে model input বানানো ঠিক হবে না; mapping যাচাই প্রয়োজন।",
    f"RSSI **{rssi.min()} থেকে {rssi.max()} dBm**; raw slot {SELECTED_BIN}-এর amplitude/RSSI Pearson r **{pearson_r:.3f}**। এটি এই trace-এ দুর্বল positive association, causal explanation নয়।",
    f"Raw slot {SELECTED_BIN}-এর 10 s block means **{min(b['amplitude_mean'] for b in blocks):.2f} থেকে {max(b['amplitude_mean'] for b in blocks):.2f}**। সময়ের সঙ্গে raw level বদলেছে; এর কারণ এই notebook নির্ধারণ করেনি।",
]
display(Markdown("\\n\\n".join(f"{i+1}. {value}" for i,value in enumerate(observations))))

analysis_metrics={
    'session_id':SESSION_ID,'analysis_scope':'raw exploration only',
    'manual_readings_bpm':pulse.tolist(),'manual_reference_mean_bpm':pulse_mean,
    'manual_reference_synchronized':False,'records':N,'observed_csi_rate_hz':observed_rate,
    'p95_relative_jitter_ms':jitter_p95,'invalid_raw_slots':invalid_bins,'all_zero_raw_slots':zero_bins,
    'example_slot':SELECTED_BIN,'example_amplitude_mean':float(chosen_amplitude.mean()),
    'example_amplitude_population_sd':float(chosen_amplitude.std(ddof=0)),
    'example_amplitude_rssi_pearson':pearson_r,'device_counter_delta':counter_delta,
    'stats_interval_seconds':stats_seconds,'udp_receive_rate_hz':udp_rate,
    'descriptive_10s_blocks':blocks,'raw_csv_sha256':SOURCE_HASH,
    'filtering_applied':False,'smoothing_applied':False,'resampling_applied':False,
    'normalization_applied':False,'heart_rate_estimated_from_CSI':False,
}
(FIG_DIR/'analysis_metrics.json').write_text(json.dumps(analysis_metrics,ensure_ascii=False,indent=2),encoding='utf-8')
''')
md("""
## পরের preprocessing ধাপের জন্য নোট

Timing jitter, invalid/null layout এবং raw spikes উপরে দেখা হয়েছে। পরের notebook-এ আলাদাভাবে verified coefficient mapping,
timestamp-aware regular sampling, DC removal ও paper-based filters পরীক্ষা করা যাবে। এই notebook-এর raw arrays-এর ওপর
সেগুলো এখন প্রয়োগ করা হয়নি। Manual mean 89 BPM session-level reference হিসেবে থাকবে; synchronized readings পেলে
পরবর্তী window-level evaluation আরও নির্ভরযোগ্যভাবে করা যাবে।

কারো heartbeat detect হয়েছে বা CSI থেকে 89 BPM predict হয়েছে—এই notebook এমন ফল দেয় না।
""")
code('''
assert hashlib.sha256((SESSION/'raw.csv').read_bytes()).hexdigest()==SOURCE_HASH, 'Raw CSV changed.'
show_table(['Reproducibility item','Value'],[
    ['Python',platform.python_version()],['NumPy',np.__version__],['Matplotlib',matplotlib.__version__],
    ['Raw data file','raw.csv in session '+SESSION_ID],
    ['Reference source','Six pressure-meter pulse readings reported by the user'],
    ['Raw CSV unchanged','SHA-256 verified'],
    ['Records retained',f'{N:,}'],
    ['Figure outputs','artifacts/figures/raw_exploration_'+SESSION_ID],
])
''')

notebook = {
    "nbformat": 4, "nbformat_minor": 5, "cells": cells,
    "metadata": {
        "kernelspec": {"display_name": "Python 3 (Pulse-Fi .venv)", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": sys.version.split()[0]},
        "pulsefi": {"session_id": SESSION_ID, "scope": "raw exploration", "raw_csv_sha256": raw_hash_before},
    },
}
NOTEBOOK.parent.mkdir(parents=True, exist_ok=True)
mpl_config = ROOT / "artifacts/reports/.matplotlib"
mpl_config.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(mpl_config)
os.environ["PYTHONUTF8"] = "1"

try:
    import nbformat
    from nbclient import NotebookClient
    import ipykernel
except ImportError:
    # Execute ordinary Python cell bodies locally. Only Jupyter display hooks are
    # adapted: the saved notebook retains its original IPython imports/magic.
    # This makes figure generation independent of optional notebook downloads.
    import base64
    import contextlib
    import io
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    class RichText:
        def __init__(self, data, mime):
            self.data, self.mime = data, mime

    active_outputs = []

    def display_local(value):
        if isinstance(value, RichText):
            data = {value.mime: value.data}
        else:
            data = {"text/plain": repr(value)}
        active_outputs.append({"output_type": "display_data", "data": data, "metadata": {}})

    def show_local(*args, **kwargs):
        for number in plt.get_fignums():
            figure = plt.figure(number)
            buffer = io.BytesIO()
            figure.savefig(buffer, format="png", dpi=110, bbox_inches="tight")
            active_outputs.append({"output_type": "display_data", "metadata": {},
                                   "data": {"image/png": base64.b64encode(buffer.getvalue()).decode("ascii")}})

    class OutputStream(io.TextIOBase):
        def __init__(self, name):
            self.name = name

        def write(self, value):
            if value:
                if active_outputs and active_outputs[-1].get("output_type") == "stream" and active_outputs[-1]["name"] == self.name:
                    active_outputs[-1]["text"] += value
                else:
                    active_outputs.append({"output_type": "stream", "name": self.name, "text": value})
            return len(value)

        def flush(self):
            pass

    namespace = {"__name__": "__main__", "display": display_local,
                 "HTML": lambda value: RichText(value, "text/html"),
                 "Markdown": lambda value: RichText(value, "text/markdown")}
    plt.show = show_local
    execution_count = 0
    for cell in cells:
        if cell["cell_type"] != "code":
            continue
        execution_count += 1
        active_outputs = cell["outputs"]
        source = "\n".join(line for line in cell["source"].splitlines()
                           if line.strip() not in {"%matplotlib inline", "from IPython.display import HTML, Markdown, display"})
        with contextlib.redirect_stdout(OutputStream("stdout")), contextlib.redirect_stderr(OutputStream("stderr")):
            exec(compile(source, f"{NOTEBOOK.name}:cell-{execution_count}", "exec"), namespace)
        cell["execution_count"] = execution_count
    notebook["metadata"]["pulsefi"]["execution_method"] = "Local Python cell execution with HTML/Markdown/Matplotlib display adapters"
else:
    # Register a local kernel rather than changing global Jupyter settings.
    jupyter_base = ROOT / "artifacts/reports/.jupyter"
    kernel_dir = jupyter_base / "kernels/pulsefi-local"
    kernel_dir.mkdir(parents=True, exist_ok=True)
    (kernel_dir / "kernel.json").write_text(json.dumps({
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Pulse-Fi local Python", "language": "python",
    }), encoding="utf-8")
    for key, directory in {
        "JUPYTER_PATH": jupyter_base, "JUPYTER_RUNTIME_DIR": jupyter_base / "runtime",
        "IPYTHONDIR": ROOT / "artifacts/reports/.ipython",
    }.items():
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(directory)
    notebook = nbformat.from_dict(notebook)
    nbformat.validate(notebook)
    NotebookClient(notebook, timeout=180, kernel_name="pulsefi-local",
                   resources={"metadata": {"path": str(NOTEBOOK.parent)}}).execute()
    notebook["metadata"]["pulsefi"]["execution_method"] = "nbclient / local IPython kernel"
    nbformat.validate(notebook)

code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
assert [cell["execution_count"] for cell in code_cells] == list(range(1, len(code_cells)+1))
assert not any(output["output_type"] == "error" for cell in code_cells for output in cell["outputs"])
if hashlib.sha256((SESSION / "raw.csv").read_bytes()).hexdigest() != raw_hash_before:
    raise RuntimeError("Raw input was modified")
NOTEBOOK.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"notebook": str(NOTEBOOK), "cells": len(cells),
                  "executed_code_cells": len(code_cells), "execution_method": notebook["metadata"]["pulsefi"]["execution_method"],
                  "reference_mean_bpm": reference["arithmetic_mean_bpm"],
                  "raw_csv_unchanged": True}, indent=2))
