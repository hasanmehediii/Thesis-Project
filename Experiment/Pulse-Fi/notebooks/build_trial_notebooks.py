"""Create and execute raw and preprocessing notebooks for the selected ten trials."""
from pathlib import Path

from notebook_runtime import NotebookBuilder

ROOT = Path(__file__).resolve().parents[1]

SETUP = r'''
from pathlib import Path
import csv, hashlib, html, json, sys
from collections import Counter
import numpy as np
import matplotlib.pyplot as plt
from IPython.display import HTML, Markdown, display
%matplotlib inline

def find_root():
    for base in [Path.cwd(), *Path.cwd().parents]:
        for candidate in (base, base / "Experiment/Pulse-Fi"):
            if (candidate / "data/dataset_manifest.json").is_file() and (candidate / "preprocessing/dsp.py").is_file():
                return candidate.resolve()
    raise FileNotFoundError("Open this notebook inside the repository containing data/dataset_manifest.json.")

ROOT = find_root()
sys.path[:0] = [str(ROOT), str(ROOT / "notebooks")]
from trial_analysis import (DEFAULT_CONFIG, load_dataset, raw_metrics, run_processing,
    segment_inventory, verify_inputs, write_csv, write_json)
from preprocessing import dsp
DATA = load_dataset(ROOT)
TRIALS = DATA["trials"]
RAW = raw_metrics(DATA)
COLORS = {"empty_link": "#177e89", "seated_still": "#c46a28"}
LABELS = {"empty_link": "Without person", "seated_still": "Seated"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": .16, "figure.dpi": 110})

def fmt(value):
    if value is None: return "—"
    if isinstance(value, (float, np.floating)): return f"{value:.3f}"
    return str(value)

def table(headers, rows):
    head = "".join("<th>" + html.escape(str(x)) + "</th>" for x in headers)
    body = "".join("<tr>" + "".join("<td>"+html.escape(fmt(x))+"</td>" for x in row)+"</tr>" for row in rows)
    display(HTML('<style>.trial-table{border-collapse:collapse;font-size:14px}.trial-table th,.trial-table td{padding:7px 10px;text-align:left;border-bottom:1px solid #ddd}.trial-table th{background:#edf2f5!important;color:#172033!important;-webkit-text-fill-color:#172033!important;font-weight:600}</style><div style="overflow:auto"><table class="trial-table"><tr>'+head+'</tr>'+body+'</table></div>'))

def finish(fig, name):
    fig.savefig(FIG_DIR / (name+".png"), dpi=145, bbox_inches="tight")
    plt.show()
    plt.close(fig)

print("Input: 10 selected trials, one participant, TX–RX separation 0.825 m.")
print("Total CSI rows:", sum(len(t["rows"]) for t in TRIALS))
print("Common provisional feature slots:", DATA["slots"].tolist())
print("Every input CSV matches its recorded SHA-256 and its convenient Data/ copy.")
'''


def raw_notebook():
    nb = NotebookBuilder()
    md, code = nb.markdown, nb.code
    md("""
    # Your ten CSI trials: raw-data inspection

    **2 November 2026 · 82.5 cm · five seated + five without-person recordings**

    This notebook uses only the ten selected sessions in `data/dataset_manifest.json`.
    Faulty and superseded attempts are excluded. `S1–S5` denote seated trials;
    `E1–E5` denote no-person-between-sensors controls. The controls have **no BPM label**.
    Your seated references are **83, 92, 95, 96 and 93 BPM**. Each is one manually
    entered display reading with unknown timing/averaging, rather than synchronized beat data.

    The questions are: Is the data internally consistent? How does the radio channel differ
    between conditions? What limits a later Pulse-Fi implementation? Raw files remain unchanged.
    The separate **04_ten_trials_preprocessing.ipynb** implements signal processing.
    """)
    code(SETUP + '''
FIG_DIR = ROOT / "artifacts/figures/ten_trials_raw_20261102"
FIG_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR = ROOT / "artifacts/reports/ten_trials_20261102"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
write_csv(REPORT_DIR / "raw_trial_metrics.csv", RAW)
''')
    md("""
    ## 1. Decode and validity checks

    Each row contains 128 signed bytes: 64 **complex byte-pair slots** in imaginary/real order.
    Magnitude is `sqrt(I² + Q²)`. If `first_word_invalid=1`, the first four bytes
    (slots 0 and 1) are masked. Constant slots are excluded from provisional features.
    The common mask is the intersection across trials, without consulting BPM.

    The local firmware enables LLTF only. We keep one HT20/data/STBC0/channel-6 profile for
    numerical comparisons and retain other PHY rows in the raw audit. A matching length alone
    is insufficient justification for mixing different packet types. MCS variation is reported.
    The retained feature count is **not** a claim that every slot is an independently calibrated,
    physiologically useful subcarrier. Physical active/pilot mapping still needs verification.
    """)
    code('''
table(["Trial", "Reference BPM", "Boot ID", "Raw rows", "HT20 rows", "Other PHY rows", "Mean RSSI (dBm)", "Endpoint hits (%)"],
    [[r["trial"], r["reference_bpm"], r["boot_id"], r["raw_rows"], r["ht20_rows"],
      r["excluded_other_phy_rows"], r["rssi_mean_dbm"], 100*r["endpoint_hit_fraction"]] for r in RAW])
print("Excluded raw slots:", sorted(set(range(64))-set(DATA["slots"])))
print("Other PHY rows retained in raw files, excluded from preprocessing:", sum(r["excluded_other_phy_rows"] for r in RAW))
table(["Trial", "MCS record counts"], [[t["name"], json.dumps(t["mcs_counts"],sort_keys=True)] for t in TRIALS])
''')
    md("""
    ## 2. Transport coverage is different from continuous signal coverage

    Rates below describe the selected HT20 CSI rows, not guaranteed transmitted UDP probes.
    Intervals use receiver callback timestamps. They include software timing uncertainty.
    A one-minute file can contain discontinuities; interpolation must not silently fill them.
    """)
    code('''
table(["Trial", "Span (s)", "Rate (Hz)", "Median interval (ms)", "P95 interval (ms)", "Max gap (ms)", ">50 ms gaps"],
    [[r["trial"], r["ht20_span_s"], r["ht20_rate_hz"], r["median_interval_ms"], r["p95_interval_ms"],
      r["max_gap_ms"], r["gaps_over_50ms"]] for r in RAW])
fig, axes = plt.subplots(1,2,figsize=(13,4.2),constrained_layout=True)
x=np.arange(10); colors=[COLORS[t["condition"]] for t in TRIALS]
axes[0].bar(x,[r["ht20_rate_hz"] for r in RAW],color=colors)
axes[0].axhline(80,color="#334155",ls="--",lw=1,label="Nominal 80 Hz")
axes[0].set(xticks=x,xticklabels=[t["name"] for t in TRIALS],ylim=(65,83),ylabel="Selected CSI records / second",title="Observed record rates")
axes[0].legend(fontsize=9)
for i,t in enumerate(TRIALS):
    dt=np.diff(t["t"]); bad=dt>.05
    axes[1].scatter(t["t"][1:][bad],np.full(bad.sum(),i),s=12+np.minimum(dt[bad]*350,160),color=COLORS[t["condition"]],alpha=.7)
axes[1].set(yticks=x,yticklabels=[t["name"] for t in TRIALS],xlabel="Time since first receiver record (s)",xlim=(0,60),title="Gaps >50 ms; marker size reflects duration")
axes[1].invert_yaxis()
finish(fig,"01_transport_and_gap_locations")
''')
    md("""
    ## 3. Signal-level differences and the receiver-boot confound

    RSSI measures received power. Relative amplitude variation is the median across slots
    of `slot standard deviation / slot mean`. Statistics use each trial as one observation,
    rather than treating thousands of correlated packets as independent experiments.

    Both condition and collection/boot history can change the channel. Most original empty-link
    recordings are in one boot, while most repeated seated recordings are in another.
    Firmware uses automatic CSI scaling; raw amplitude is not calibrated received power.
    These plots describe this dataset and do not establish a general occupancy classifier.
    """)
    code('''
fig,axes=plt.subplots(1,2,figsize=(13,4.4),constrained_layout=True)
boots=sorted({t["boot_id"] for t in TRIALS}); markers={b:m for b,m in zip(boots,["o","^"])}
for i,(t,r) in enumerate(zip(TRIALS,RAW)):
    for ax,value in zip(axes,[r["rssi_mean_dbm"],r["median_slot_cv"]]):
        ax.scatter(i,value,s=85,color=COLORS[t["condition"]],marker=markers[t["boot_id"]],edgecolor="white",linewidth=.7)
for ax in axes: ax.set(xticks=np.arange(10),xticklabels=[t["name"] for t in TRIALS])
axes[0].set(ylabel="Trial mean RSSI (dBm)",title="Received power differs with condition and boot")
axes[1].set(ylabel="Median slot coefficient of variation",title="Empty-link variation is not zero")
from matplotlib.lines import Line2D
legend=[Line2D([],[],marker="o",ls="",color=COLORS[c],label=LABELS[c]) for c in COLORS]
legend += [Line2D([],[],marker=markers[b],ls="",color="#475569",label="Boot "+b) for b in boots]
fig.legend(handles=legend,loc="outside lower center",ncol=4,frameon=False,fontsize=9)
finish(fig,"02_condition_and_boot_differences")
boot_rows=[]
for b in boots:
    for condition in COLORS:
        group=[r for r in RAW if r["boot_id"]==b and r["condition"]==condition]
        boot_rows.append([b,LABELS[condition],len(group),np.mean([r["rssi_mean_dbm"] for r in group]),np.mean([r["median_slot_cv"] for r in group])])
table(["Boot", "Condition", "Trials", "Mean of trial RSSI (dBm)", "Mean of trial relative variation"],boot_rows)
''')
    md("""
    ## 4. A fixed slot across all ten trials

    Slot 20 is fixed in advance for illustrations; it was not chosen because a peak matches
    your BPM. Lines use observed HT20 samples. Baseline, scale and variations change between
    trials. Visible fluctuations may include motion, propagation, gain/scaling and radio noise.
    """)
    code('''
fig,axes=plt.subplots(2,5,figsize=(16,6),sharex=True,constrained_layout=True)
for ax,t in zip(axes.flat,TRIALS):
    ax.plot(t["t"][::2],t["amplitude"][::2,20],lw=.55,color=COLORS[t["condition"]])
    label=f"{t['name']}"+(f" · reference {t['heart_rate_bpm']:g} BPM" if t["heart_rate_bpm"] is not None else " · no person")
    ax.set(title=label,xlim=(0,60))
for ax in axes[-1]: ax.set_xlabel("Receiver time (s)")
for ax in axes[:,0]: ax.set_ylabel("Slot 20 magnitude (raw units)")
finish(fig,"03_fixed_slot_raw_traces")
''')
    md("""
    ## 5. All retained slots: relative changes over time

    These heatmaps standardize **only for display** using each trial/slot mean and standard
    deviation. This is not preprocessing or physiological calibration. A vertical stripe affecting
    many slots together is a common radio-channel fluctuation; its origin is not identified here.
    """)
    code('''
fig,axes=plt.subplots(2,5,figsize=(16,6.5),sharex=True,sharey=True,constrained_layout=True)
for ax,t in zip(axes.flat,TRIALS):
    a=t["values"]; z=(a-a.mean(axis=0))/a.std(axis=0)
    im=ax.pcolormesh(t["t"][::4],np.arange(len(DATA["slots"])),z[::4].T,cmap="RdBu_r",vmin=-3,vmax=3,shading="nearest",rasterized=True)
    ax.set(title=t["name"],xlim=(0,60)); ax.grid(False)
for ax in axes[-1]: ax.set_xlabel("Receiver time (s)")
for ax in axes[:,0]: ax.set_ylabel("Retained feature position")
fig.colorbar(im,ax=axes.ravel().tolist(),label="Per-slot display z score",shrink=.8)
finish(fig,"04_all_slot_heatmaps")
''')
    md("""
    ## 6. Which slots carry variation?

    Lines below summarize five trials in each condition; shaded regions show their full
    trial-to-trial range, not confidence intervals. Null/constant byte positions remain excluded.
    A larger variance is not automatically a better heartbeat feature: empty-link recordings
    can have substantial variance too. Slots are correlated, so 53 features are not 53 replicates.
    """)
    code('''
fig,axes=plt.subplots(1,2,figsize=(13,4.2),constrained_layout=True)
for condition,color in COLORS.items():
    group=[t for t in TRIALS if t["condition"]==condition]
    means=np.stack([t["values"].mean(axis=0) for t in group])
    cv=np.stack([t["values"].std(axis=0)/t["values"].mean(axis=0) for t in group])
    for ax,values in zip(axes,[means,cv]):
        ax.plot(DATA["slots"],np.median(values,axis=0),color=color,label=LABELS[condition])
        ax.fill_between(DATA["slots"],values.min(axis=0),values.max(axis=0),color=color,alpha=.12)
for ax in axes: ax.set_xlabel("Observed raw byte-pair slot"); ax.legend(fontsize=9)
axes[0].set(ylabel="Mean raw magnitude",title="Slot profiles: median and trial range")
axes[1].set(ylabel="Standard deviation / mean",title="Relative variation is present in both conditions")
finish(fig,"05_slot_profiles")
''')
    md("""
    ## 7. What can we take forward?

    The processing notebook uses the same data/mask, segments on gaps above 50 ms, interpolates
    within those segments to 80 Hz, and explicitly excludes filter edges. Its main purpose is
    to test whether the paper-style processing yields a reproducible physiological candidate,
    using the empty-link data as a necessary background comparison.
    """)
    code('''
group_summary={}
for condition in COLORS:
    rows=[r for r in RAW if r["condition"]==condition]
    group_summary[condition]={k:float(np.mean([r[k] for r in rows])) for k in ["rssi_mean_dbm","median_slot_cv"]}
delta=group_summary["seated_still"]["rssi_mean_dbm"]-group_summary["empty_link"]["rssi_mean_dbm"]
display(Markdown(f"""
**Observed findings**

- The dataset contains **{sum(r['raw_rows'] for r in RAW):,} CSI records** and **{len(DATA['slots'])} common provisional amplitude features**.
- **{sum(r['excluded_other_phy_rows'] for r in RAW)} nonmatching PHY rows** are retained in raw files and excluded from numerical preprocessing.
- The equal-trial mean RSSI is **{group_summary['seated_still']['rssi_mean_dbm']:.2f} dBm seated** versus **{group_summary['empty_link']['rssi_mean_dbm']:.2f} dBm without a person**, a seated-minus-control difference of **{delta:.2f} dB**.
- Mean trial relative variation is **{group_summary['seated_still']['median_slot_cv']:.3f} seated** versus **{group_summary['empty_link']['median_slot_cv']:.3f} without a person**. In this experiment, the empty-link condition is more variable by this measure; assuming empty CSI is flat would be wrong.
- Condition, boot and collection time are unevenly distributed. These measurements show channel differences, not validated general occupancy or heartbeat detection.
- One-minute transport coverage does not imply every trial supports a continuous 30-second analysis window under a strict gap/edge policy.
"""))
write_json(REPORT_DIR/"raw_analysis_report.json",{"trial_metrics":RAW,"group_summary":group_summary,
    "common_slots":DATA["slots"].tolist(),"input_sha256":DATA["hashes"],
    "limitations":["single subject","two unbalanced receiver boots","unsynchronized manual references","automatic CSI scaling","uncalibrated physical slot mapping"]})
print("Input integrity rechecked:",verify_inputs(DATA),"files unchanged.")
print("Raw figures:",FIG_DIR)
print("Raw tables/report:",REPORT_DIR)
''')
    md("""
    ## References and scope

    [Espressif CSI format](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)
    documents signed imaginary/real components and `first_word_invalid`. The exact active/pilot
    mask is not validated here. The local firmware settings and observed 128-byte layout are
    audited together. The [Pulse-Fi short paper](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf)
    motivates amplitude processing, but this one-subject, 0.825 m, 60-second-per-trial dataset
    is an adaptation, rather than a reproduction of its experimental validation.
    """)
    return nb


def preprocessing_notebook():
    nb = NotebookBuilder()
    md, code = nb.markdown, nb.code
    md("""
    # Your ten CSI trials: preprocessing and periodicity checks

    This is a separate notebook from raw-data inspection. It implements the Pulse-Fi-inspired
    amplitude pipeline on your selected ten recordings and saves derived arrays/windows.
    It asks whether the resulting periodicity is consistent with the manual seated references
    **and distinguishable from background periodicity in the controls**.

    Signal processing and peak selection use no BPM values. The manual references are overlaid
    only afterward. No trained LSTM or synchronized heart-rate accuracy is claimed.
    """)
    code(SETUP + '''
CONFIG=dict(DEFAULT_CONFIG)
RUN=run_processing(DATA,CONFIG)
PROCESSED=RUN["results"]
RECORDS=RUN["records"]
FIG_DIR=ROOT/"artifacts/figures"/RUN["out"].name
FIG_DIR.mkdir(parents=True,exist_ok=True)
print("Derived arrays and reports:",RUN["out"])
print("Configuration:",json.dumps(CONFIG,indent=2))
''')
    md("""
    ## 1. Reproducible processing choices

    | Stage | Setting and interpretation |
    |---|---|
    | Input | Manifest-selected sessions, checksum verified; common provisional 53-slot mask; matching HT20 profile |
    | Time | Receiver callback timestamp; split above 50 ms, do not interpolate across a split |
    | Resampling | Linear interpolation at 80 Hz, only inside observed segments, no extrapolation |
    | Segment policy | Process segments at least 20 s long; exclude 5 s at each edge |
    | DC removal | Subtract each segment/slot mean |
    | Butterworth | Prototype order 3, 0.8–2.17 Hz; forward/backward SOS, odd padding 21 samples |
    | Smoothing | Savitzky–Golay, 15 samples, polynomial order 3 |
    | Main PSD | 10 s periodic-Hann Welch windows, 50% overlap; no zero padding |
    | Aggregate | Normalize each slot by its band power, then take the median slot PSD; no BPM-based slot choice |
    | Window exports | 10/20/30 s, 5 s stride; per-window/per-slot z scores; all rows retain their session/segment identity |

    The [Pulse-Fi paper, Section IV](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf)
    specifies DC removal, the Butterworth band/order and SG settings. Resampling, gap/edge rules,
    forward/backward filtering and the spectral aggregate are explicit choices for this analysis.
    A third-order prototype produces a sixth-order one-pass bandpass; forward/backward application
    squares the magnitude response. This notebook is offline and noncausal.

    A 10 s PSD window has **0.1 Hz = 6 BPM bin spacing**, with Hann equivalent noise bandwidth
    **0.15 Hz = 9 BPM**. It does not support a sub-BPM precision claim.
    """)
    code('''
import io,unittest
from preprocessing import test_dsp,test_trial_analysis
suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(m) for m in [test_dsp,test_trial_analysis]])
log=io.StringIO()
checks=unittest.TextTestRunner(stream=log,verbosity=1).run(suite)
print(log.getvalue())
assert checks.wasSuccessful(),"Stop: numerical verification failed."
f=np.linspace(.05,5,1600)
sos=dsp.butterworth_bandpass_sos(*CONFIG["band_hz"],CONFIG["fs_hz"],CONFIG["prototype_order"])
gain=abs(dsp.sos_response(sos,f,CONFIG["fs_hz"]))
sg=dsp.savgol_coefficients(CONFIG["savgol_samples"],CONFIG["savgol_order"])
sg_gain=abs(np.exp(-2j*np.pi*f[:,None]*np.arange(len(sg))/CONFIG["fs_hz"])@sg)
fig,ax=plt.subplots(figsize=(11,3.7),constrained_layout=True)
ax.plot(f,gain,label="One-pass Butterworth")
ax.plot(f,gain**2,label="Forward/backward Butterworth")
ax.plot(f,gain**2*sg_gain,label="Forward/backward + SG",ls="--")
ax.axvspan(*CONFIG["band_hz"],color="#94a3b8",alpha=.12)
ax.set(xlabel="Frequency (Hz)",ylabel="Amplitude gain",title="The filter selects a band; it cannot identify the source of its energy",ylim=(0,1.08))
ax.legend(fontsize=9)
finish(fig,"01_filter_response")
''')
    md("""
    ## 2. How much survives the gap and edge policy?

    Grey spans show eligible source segments (at least 20 s); colored spans show the edge-valid
    cores that can be used for diagnostics/windows. Other portions stay in the untouched raw
    recording but are not turned into continuous training examples.
    """)
    code('''
table(["Trial","Segments","Processed segments","Longest (s)","Edge-valid (s)","Welch 10 s windows"],
    [[r["trial"],r["total_segments"],r["processed_segments"],r["longest_segment_s"],r["edge_valid_s"],r["welch_10s_windows"]] for r in RECORDS])
fig,ax=plt.subplots(figsize=(12,4.6),constrained_layout=True)
for i,result in enumerate(PROCESSED):
    color=COLORS[result["trial"]["condition"]]
    for segment in result["segments"]:
        t=segment["t"]; valid=t[segment["edge_valid"]]
        ax.plot([t[0],t[-1]],[i,i],lw=10,color="#d8dce2",solid_capstyle="butt")
        if len(valid): ax.plot([valid[0],valid[-1]],[i,i],lw=7,color=color,solid_capstyle="butt")
ax.set(yticks=np.arange(10),yticklabels=[r["trial"] for r in RECORDS],xlabel="Receiver time (s)",xlim=(0,60),title="Primary 50 ms gap policy: eligible segments and edge-valid cores")
ax.invert_yaxis()
finish(fig,"02_retained_timing_segments")
''')
    md("""
    ## 3. Each processing stage, illustrated with fixed trial S2 and slot 20

    S2 and slot 20 are chosen by identifier, not by closeness to a BPM. Every segment is
    processed separately. Grey edge regions are excluded. The bandpass reduces the signal
    to the chosen frequency range; visually rhythmic output is expected even for band-limited noise.
    """)
    code('''
example=next(r for r in PROCESSED if r["trial"]["name"]=="S2")
slot=int(np.flatnonzero(DATA["slots"]==CONFIG["fixed_example_slot"])[0])
fig,axes=plt.subplots(4,1,figsize=(13,9),sharex=True,constrained_layout=True)
for ax,key,label in zip(axes,["raw","dc","filtered","smoothed"],["80 Hz resampled amplitude","After per-segment DC removal","After Butterworth bandpass","After Savitzky–Golay smoothing"]):
    for segment in example["segments"]:
        t=segment["t"]
        ax.plot(t,segment[key][:,slot],lw=.7,color=COLORS["seated_still"])
        ax.axvspan(t[0],t[0]+CONFIG["edge_s"],color="#cbd5e1",alpha=.35)
        ax.axvspan(t[-1]-CONFIG["edge_s"],t[-1],color="#cbd5e1",alpha=.35)
    ax.set(ylabel="Raw amplitude units",title=label)
axes[-1].set(xlabel="Receiver time (s)",xlim=(0,60))
finish(fig,"03_before_after_stages_S2_slot20")
''')
    md("""
    ## 4. Spectra for all trials, with the controls shown equally

    Curves are median per-slot spectra after unit-band-power normalization; their height is
    a spectral-shape diagnostic, not absolute signal power. Grey is resampled/DC-removed input;
    colored is filtered/smoothed output. Dashed vertical lines mark the seated manual references.
    Every output has energy in the chosen band, including controls. A band peak alone is not
    proof of a heartbeat. We do not select the closest-to-reference peak among 53 slots.
    """)
    code('''
fig,axes=plt.subplots(2,5,figsize=(16,7),sharex=True,sharey=True,constrained_layout=True)
for ax,result in zip(axes.flat,PROCESSED):
    trial=result["trial"]; spectrum=result["spectral"]
    if spectrum is None: ax.set_title(trial["name"]+" · insufficient core"); continue
    f=spectrum["frequency_hz"]
    ax.semilogy(f,np.maximum(spectrum["raw_aggregate"],1e-6),color="#9ca3af",lw=.9)
    ax.semilogy(f,np.maximum(spectrum["aggregate"],1e-6),color=COLORS[trial["condition"]],lw=1.5)
    ax.axvspan(*CONFIG["band_hz"],color="#cbd5e1",alpha=.12)
    if trial["heart_rate_bpm"] is not None: ax.axvline(trial["heart_rate_bpm"]/60,color="#111827",ls="--",lw=1)
    ax.set(title=f"{trial['name']} · peak {result['record']['spectral_candidate_bpm']:.0f} BPM-equiv.",xlim=(.2,3),ylim=(.015,15))
for ax in axes[-1]: ax.set_xlabel("Frequency (Hz)")
for ax in axes[:,0]: ax.set_ylabel("Normalized spectral density")
from matplotlib.lines import Line2D
fig.legend(handles=[Line2D([],[],color="#9ca3af",label="Before bandpass"),
    Line2D([],[],color="#475569",label="After bandpass + SG"),
    Line2D([],[],color="#111827",ls="--",label="Manual seated BPM / 60")],
    loc="outside lower center",ncol=3,frameon=False,fontsize=9)
finish(fig,"04_input_output_spectra_all_trials")
table(["Trial","Manual BPM","PSD candidate*","ACF candidate*","Abs. PSD/reference difference*","Raw band fraction"],
    [[r["trial"],r["reference_bpm"],r["spectral_candidate_bpm"],r["acf_candidate_bpm"],r["manual_reference_difference_bpm"],r["raw_hr_band_fraction"]] for r in RECORDS])
print("* BPM-equivalent diagnostic candidates and unsynchronized-reference differences, not validated estimates or an accuracy metric.")
''')
    md("""
    ## 5. Do individual slots agree? Does autocorrelation add support?

    Histogram entries are **correlated feature slots**, not independent trials. The candidate
    is the strongest bin inside the preset band for each slot. We display the whole distribution
    rather than choosing whichever slot agrees with the manual reference. Autocorrelation uses
    the longest edge-valid core and takes the median normalized ACF across all retained slots.
    Controls can also have positive periodic autocorrelation after bandpass filtering.
    """)
    code('''
fig,axes=plt.subplots(2,5,figsize=(16,6),sharex=True,sharey=True,constrained_layout=True)
for ax,result in zip(axes.flat,PROCESSED):
    t=result["trial"]; spectrum=result["spectral"]
    if spectrum is None: continue
    ax.hist(spectrum["per_slot_peak_bpm"],bins=np.arange(45,136,6),color=COLORS[t["condition"]],alpha=.8)
    if t["heart_rate_bpm"] is not None: ax.axvline(t["heart_rate_bpm"],color="#111827",ls="--")
    ax.set(title=t["name"],xlim=(45,135))
for ax in axes[-1]: ax.set_xlabel("Slot peak (BPM-equivalent)")
for ax in axes[:,0]: ax.set_ylabel("Number of correlated slots")
finish(fig,"05_slot_peak_distributions")
fig,axes=plt.subplots(2,5,figsize=(16,6),sharex=True,sharey=True,constrained_layout=True)
for ax,result in zip(axes.flat,PROCESSED):
    t=result["trial"]; spectrum=result["spectral"]
    if spectrum is None: continue
    ax.plot(spectrum["acf_lag_s"],spectrum["median_acf"],color=COLORS[t["condition"]])
    ax.axvspan(1/CONFIG["band_hz"][1],1/CONFIG["band_hz"][0],color="#cbd5e1",alpha=.18)
    if t["heart_rate_bpm"] is not None: ax.axvline(60/t["heart_rate_bpm"],color="#111827",ls="--",lw=1)
    ax.axhline(0,color="#64748b",lw=.6)
    ax.set(title=t["name"],xlim=(0,2),ylim=(-.85,1.05))
for ax in axes[-1]: ax.set_xlabel("Lag (s)")
for ax in axes[:,0]: ax.set_ylabel("Median normalized autocorrelation")
finish(fig,"06_autocorrelation_all_trials")
''')
    md("""
    ## 6. Sensitivity: conclusions must not depend on convenient gap filling

    The primary gap limit stays **50 ms**. Alternatives at 100 and 250 ms are diagnostics only;
    they bridge larger unobserved intervals and are not silently promoted into the main result.
    A change in candidate can come from changed time coverage, interpolation and filter boundaries.
    We do not pick the setting that happens to match a known BPM.
    """)
    code('''
names=[t["name"] for t in TRIALS]; gaps=[50.,100.,250.]
candidates=np.array([[next(r["spectral_candidate_bpm"] for r in RUN["sensitivity"] if r["trial"]==name and r["gap_limit_ms"]==gap) for gap in gaps] for name in names],dtype=float)
coverage=np.array([[next(r["edge_valid_s"] for r in RUN["sensitivity"] if r["trial"]==name and r["gap_limit_ms"]==gap) for gap in gaps] for name in names])
fig,axes=plt.subplots(1,2,figsize=(12,6),constrained_layout=True)
for ax,values,title,cmap in zip(axes,[candidates,coverage],["BPM-equivalent spectral candidate","Edge-valid data (seconds)"],["viridis","Blues"]):
    image=ax.imshow(values,aspect="auto",cmap=cmap)
    ax.set(yticks=np.arange(10),yticklabels=names,xticks=np.arange(3),xticklabels=["50 ms / PRIMARY","100 ms / diagnostic","250 ms / diagnostic"],title=title)
    ax.grid(False)
    for i in range(10):
        for j in range(3):
            rgba=image.cmap(image.norm(values[i,j]))
            luminance=.2126*rgba[0]+.7152*rgba[1]+.0722*rgba[2]
            ax.text(j,i,f"{values[i,j]:.0f}" if ax is axes[0] else f"{values[i,j]:.1f}",ha="center",va="center",color="white" if luminance<.45 else "#172033",fontsize=10)
    fig.colorbar(image,ax=ax,shrink=.7)
finish(fig,"07_gap_policy_sensitivity")
''')
    md("""
    ## 7. Windowed arrays for the next implementation step

    Exported `X` arrays have `(windows, time, 53 features)` shape and are standardized per
    window/slot. Each row has a separate CSV manifest with session ID, segment ID, time interval,
    condition and manual trial reference. A window cannot cross a gap or session boundary.
    Empty references are `NaN` in NPZ, blank in CSV, and `null` in JSON—not zero BPM.

    **These are exploratory inputs, not a synchronized labeled training dataset.** The NPZ field
    `manual_trial_reference_bpm` is context; `label_synchronized` is false. Many overlapping windows
    from one minute do not create new independent physiological labels. A later model must split
    by session/subject before windowing/filtering; random window splits would share signal context.
    """)
    code('''
window_rows=[]
for t in TRIALS:
    window_rows.append([t["name"]]+[next(r["windows"] for r in RUN["window_counts"] if r["trial"]==t["name"] and r["window_seconds"]==seconds) for seconds in CONFIG["window_lengths_s"]])
table(["Trial","10 s windows","20 s windows","30 s windows"],window_rows)
fig,axes=plt.subplots(1,3,figsize=(14,3.8),sharey=True,constrained_layout=True)
for ax,seconds in zip(axes,CONFIG["window_lengths_s"]):
    counts=[next(r["windows"] for r in RUN["window_counts"] if r["trial"]==t["name"] and r["window_seconds"]==seconds) for t in TRIALS]
    ax.bar(np.arange(10),counts,color=[COLORS[t["condition"]] for t in TRIALS])
    ax.set(xticks=np.arange(10),xticklabels=names,title=f"{seconds}-second windows")
axes[0].set_ylabel("Overlapping windows (5 s stride)")
finish(fig,"08_window_counts")
for seconds in CONFIG["window_lengths_s"]:
    with np.load(RUN["out"]/f"windows_{seconds}s.npz",allow_pickle=False) as arrays:
        print(f"windows_{seconds}s.npz: X{arrays['X'].shape}; synchronized labels: {arrays['label_synchronized'].sum()}")
''')
    md("""
    ## 8. Findings for your Pulse-Fi implementation

    The summaries below are calculated from all ten trials, rather than a selected attractive
    waveform. This experiment tests acquisition and preprocessing feasibility; it cannot establish
    subject-independent or clinical performance from one participant and five manual readings.
    """)
    code('''
seated=[r for r in RECORDS if r["condition"]=="seated_still"]
empty=[r for r in RECORDS if r["condition"]=="empty_link"]
comparison="; ".join(f"{r['trial']}: {r['spectral_candidate_bpm']:.0f} vs {r['reference_bpm']:.0f}" for r in seated)
mean_difference=float(np.mean([r["manual_reference_difference_bpm"] for r in seated]))
empty_peaks=[r["spectral_candidate_bpm"] for r in empty]
seated30=sum(r["windows"] for r in RUN["window_counts"] if r["trial"].startswith("S") and r["window_seconds"]==30)
total_windows={seconds:sum(r["windows"] for r in RUN["window_counts"] if r["window_seconds"]==seconds) for seconds in CONFIG["window_lengths_s"]}
def sensitive_peak(name,gap):
    return next(r["spectral_candidate_bpm"] for r in RUN["sensitivity"] if r["trial"]==name and r["gap_limit_ms"]==gap)
findings=f"""
**What worked**

- Ten input sessions and their named copies passed integrity checks. A common set of **{len(DATA['slots'])} provisional amplitude slots** can be processed consistently.
- The pipeline exports resampled amplitude, DC-removed, bandpass and smoothed arrays; source-row interpolation support; filter-edge masks; spectra; and session-aware normalized windows.
- The primary gap policy yields **{total_windows[10]} ten-second**, **{total_windows[20]} twenty-second** and **{total_windows[30]} thirty-second** overlapping windows across both conditions.

**What the signals do not yet establish**

- Primary spectral candidates versus manual references are **{comparison} BPM-equivalent**. The mean absolute mismatch is **{mean_difference:.1f} BPM**, a descriptive unsynchronized-reference comparison rather than validated HR MAE.
- Empty-link spectral candidates range from **{min(empty_peaks):.0f} to {max(empty_peaks):.0f} BPM-equivalent**. Filtering background data produces band peaks and periodic-looking ACF too; absence of a person does not force a peak detector to output zero.
- Candidate frequencies change under different gap limits. For example, S4 changes from **{sensitive_peak('S4',50):.0f} to {sensitive_peak('S4',100):.0f}** and S5 from **{sensitive_peak('S5',50):.0f} to {sensitive_peak('S5',100):.0f} BPM-equivalent** at 50 versus 100 ms in this run. Picking whichever matches a label would bias the result.
- Under the primary 50 ms rule plus 5 s edge exclusions, **{seated30} seated 30-second windows** survive. The paper's 30-second input cannot simply be created by filling every gap.
- The spectral band contains only 14 FFT bins at this resolution. Slot features, windows and repeated trials are correlated; a near match in one case is insufficient evidence of heartbeat recovery.

**Useful next experiment**

1. Keep placement, antenna orientation and hardware configuration fixed; alternate conditions within each boot and record movement/cuff events.
2. Add timestamped reference-sensor readings (and its model/update rate), align its clock/delay to CSI, and collect longer uninterrupted recordings. These manual values can remain trial context.
3. Improve CSI continuity and document the LLTF active/pilot mask before finalizing a feature pipeline. Maintain the gap masks rather than treating interpolation as recovered measurements.
4. Once enough synchronized sessions exist, train an LSTM with session/subject-held-out evaluation. Keep no-person trials as negative controls or presence/quality gating, not HR regression labels of zero.
"""
display(Markdown(findings))
(RUN["out"]/"findings.md").write_text(findings.strip()+"\\n",encoding="utf-8")
write_json(ROOT/"artifacts/reports/ten_trials_20261102/latest_processing.json",{
    "processing_directory":str(RUN["out"].relative_to(ROOT)),"figure_directory":str(FIG_DIR.relative_to(ROOT)),
    "run_sha256":RUN["report"]["run_sha256"],"mean_unsynchronized_reference_mismatch_bpm":mean_difference,
    "window_counts":total_windows,"seated_30s_windows":seated30,"trials":RECORDS})
print("Input integrity rechecked:",verify_inputs(DATA),"files unchanged.")
print("Saved stages/reports:",RUN["out"])
print("Figures:",FIG_DIR)
''')
    md("""
    ## Methods references

    - [Pulse-Fi 2025, Sections IV and VI](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf): amplitude pipeline and experimental context.
    - [Espressif CSI format](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information): signed byte order and first-word validity.
    - [Butterworth order convention](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.butter.html) and [Welch PSD](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.welch.html): numerical conventions.

    The project uses its existing first-party NumPy DSP implementation, independently checked
    against analytic responses, known sines, polynomial preservation and gap/window invariants.
    Numerical correctness is separate from physiological validity. Raw data and old notebooks
    are preserved. Processing code and every input are recorded by SHA-256 in `processing_report.json`.
    """)
    return nb


if __name__ == "__main__":
    jobs=[(raw_notebook(),"03_ten_trials_raw_analysis.ipynb","raw comparison and data audit"),
          (preprocessing_notebook(),"04_ten_trials_preprocessing.ipynb","gap-aware preprocessing; no validated HR estimates")]
    for builder,name,_ in jobs:
        for index,cell in enumerate(builder.cells):
            if cell["cell_type"]=="code":
                source="\n".join(line for line in cell["source"].splitlines() if line.strip() not in
                    {"%matplotlib inline","from IPython.display import HTML, Markdown, display"})
                compile(source,f"{name}:cell-{index}","exec")
    for builder,name,purpose in jobs:
        builder.execute_and_save(ROOT/"notebooks"/name,ROOT,
            metadata={"dataset":"ten_trials_82_5cm_20261102","purpose":purpose})
