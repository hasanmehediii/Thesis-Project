"""Author and execute the second Pulse-Fi notebook using only our local code."""
from pathlib import Path
from notebook_runtime import NotebookBuilder

ROOT = Path(__file__).resolve().parents[1]
builder = NotebookBuilder()
md, code = builder.markdown, builder.code

md("""
# Pulse-Fi: CSI preprocessing ও periodicity exploration

এই notebook আগের **raw exploration**-এর পরের ধাপ। Input হলো seated session
`20261028T152555Z_7fe9ef90`; নতুন recording নেওয়া হচ্ছে না। মূল CSV অক্ষত রেখে amplitude,
timing-aware resampling, DC removal, band-pass ও smoothing-এর প্রভাব আলাদাভাবে দেখা হবে।
তারপর power spectral density (PSD) ও autocorrelation দিয়ে periodicity পরীক্ষা করা হবে।

আপনার readings `89, 84, 90, 93, 91, 87`-এর mean **89 BPM** কেবল session-level context।
Processing settings, example slots বা peak selection ওই মানের সঙ্গে মেলানোর জন্য পরিবর্তন করা হয় না।
এখানে trained model, synchronized labels বা validated heart-rate prediction তৈরি করা হচ্ছে না।
""")
md("""
## কী paper থেকে, কী আমাদের সিদ্ধান্ত

| বিষয় | এই notebook-এর specification ও উৎস |
|---|---|
| Paper settings | DC removal; Butterworth prototype order 3, 0.8–2.17 Hz; Savitzky–Golay 15 samples/order 3 |
| আমাদের offline choice | Per-segment mean subtraction; 80 Hz linear interpolation; odd-padded forward/backward SOS |
| Gap/edge policy | 50 ms-এর বড় gap-এ segment split; প্রতি প্রান্তে 5 s বাদ দিয়ে diagnostics |
| Spectral analysis | 20 s periodic Hann windows, 50% overlap; no zero padding; mean Welch PSD |
| Feature policy | Metadata-invalid বা পুরো capture-এ constant slots বাদ; বাকি slots provisional candidates |
| এখন বাকি | Verified active/pilot mask, window normalization, synchronized labeling ও model training |

Paper causal বনাম forward/backward filter এবং edge policy স্পষ্ট করে না। তাই এগুলো আমাদের documented choices।
Prototype order 3 থেকে band-pass-এর one-pass order 6 হয়; forward/backward-এ magnitude response squared
এবং effective order 12 হয়। Centered smoothing-ও future samples নেয়। এই pipeline সরাসরি live implementation নয়।

উৎস: [Pulse-Fi 2025, Sections IV/VI](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf),
[Espressif CSI format](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information),
[Butterworth order convention](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.butter.html),
[SOS forward/backward convention](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.sosfiltfilt.html),
[Welch PSD](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.welch.html)।
নিজস্ব DSP implementation আছে `preprocessing/dsp.py`-তে; অন্য repository/library-এর source code কপি করা হয়নি।
NumPy ও Matplotlib dependency হিসেবে ব্যবহৃত হয়েছে।
""")
code(r'''
from pathlib import Path
import csv, hashlib, html, importlib, io, json, platform, sys, unittest
from datetime import datetime, timezone
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
from IPython.display import HTML, Markdown, display

%matplotlib inline

SESSION_ID = "20261028T152555Z_7fe9ef90"
CONFIG = {
    "pipeline_version": "paper_offline_v1", "sampling_rate_hz": 80.0,
    "max_interpolation_gap_s": 0.05, "band_hz": [0.8, 2.17],
    "butterworth_prototype_order": 3, "application": "forward_backward_SOS",
    "odd_padding_samples": 21, "dc_removal": "per_segment_per_slot_mean",
    "savgol_window_samples": 15, "savgol_polynomial_order": 3,
    "edge_exclusion_seconds": 5.0, "welch_seconds": 20.0, "welch_overlap": 0.5,
    "feature_mask": "exclude_any_metadata_invalid_and_capture_constant_slots",
    "selected_raw_slot": 20, "example_raw_slots": [2, 8, 20, 44, 52, 60],
    "training_windows_created": False, "normalization_for_training": False,
}

def find_root():
    for base in [Path.cwd(), *Path.cwd().parents]:
        for candidate in (base, base/"Experiment/Pulse-Fi"):
            if (candidate/"data/raw"/SESSION_ID/"raw.csv").is_file(): return candidate
    raise FileNotFoundError("Open the notebook inside the Pulse-Fi project containing its raw session.")

ROOT = find_root()
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from preprocessing import dsp
importlib.reload(dsp)  # Rerun after source edits without retaining older DSP functions.
from preprocessing.dsp import (acf_peak, butterworth_bandpass_sos, contiguous_slices,
    normalized_autocorrelation, resample_contiguous, savgol_coefficients,
    savgol_smooth, sos_response, welch_psd, zero_phase_sos)

SESSION = ROOT/"data/raw"/SESSION_ID
input_names = ["raw.csv", "session.json", "capture_summary.json", "manual_reference_summary.json"]
input_hashes = {name: hashlib.sha256((SESSION/name).read_bytes()).hexdigest() for name in input_names}
dsp_hash = hashlib.sha256((ROOT/"preprocessing/dsp.py").read_bytes()).hexdigest()
configuration_hash = hashlib.sha256(json.dumps({"settings": CONFIG, "dsp_sha256": dsp_hash,
    "raw_csv_sha256": input_hashes["raw.csv"]}, sort_keys=True).encode()).hexdigest()
RUN_ID = CONFIG["pipeline_version"]+"_"+configuration_hash[:10]
OUT_DIR = ROOT/"data/processed"/SESSION_ID/RUN_ID
FIG_DIR = ROOT/"artifacts/figures"/("preprocessing_"+SESSION_ID+"_"+configuration_hash[:10])
OUT_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)
FS = CONFIG["sampling_rate_hz"]
LOW, HIGH = CONFIG["band_hz"]
SELECTED = CONFIG["selected_raw_slot"]
plt.rcParams.update({"font.size": 11, "figure.dpi": 110, "axes.grid": True,
                     "grid.alpha": .18, "axes.spines.top": False, "axes.spines.right": False})

def table(headers, records):
    header = "".join("<th>"+html.escape(str(value))+"</th>" for value in headers)
    body = "".join("<tr>"+"".join("<td>"+html.escape(str(value))+"</td>" for value in row)+"</tr>" for row in records)
    display(HTML('<div style="max-height:430px;overflow:auto"><style>.pf-table{border-collapse:collapse;font-size:14px}.pf-table th,.pf-table td{padding:7px 11px;border-bottom:1px solid #dce1e7;text-align:left}.pf-table th{background:#eef3f7}</style><table class="pf-table"><tr>'+header+'</tr>'+body+'</table></div>'))

def finish(fig, name):
    fig.savefig(FIG_DIR/(name+".png"), dpi=150, bbox_inches="tight")
    plt.show()
    plt.close(fig)

print("Session:", SESSION_ID)
print("Configuration ID:", RUN_ID)
print("Raw CSV SHA-256:", input_hashes["raw.csv"])
''')
md("""
## ১. Numerical implementation পরীক্ষা

Real data দেখার আগে known mathematical cases দিয়ে পরীক্ষা: Butterworth-এর analytical gain/cutoff,
forward/backward gain ও phase, cubic polynomial preservation, known sine-এর PSD power/frequency,
ACF period, multi-feature separation এবং বড় gap/reversed timestamp rejection।
এই checks implementation-এর numerical আচরণ যাচাই করে; ESP32 data-তে heartbeat আছে কি না যাচাই করে না।
""")
code('''
from preprocessing import test_dsp
importlib.reload(test_dsp)
suite = unittest.defaultTestLoader.loadTestsFromModule(test_dsp)
test_log = io.StringIO()
test_result = unittest.TextTestRunner(stream=test_log, verbosity=1).run(suite)
print(test_log.getvalue())
assert test_result.wasSuccessful(), "DSP checks failed; stop before interpreting the recording."
numerical_checks = {"tests_run": test_result.testsRun, "failures": len(test_result.failures),
                    "errors": len(test_result.errors), "successful": test_result.wasSuccessful()}
''')
md("""
## ২. CSV decode, layout ও feature mask

128 signed bytes → 64 complex slots; byte order **imaginary, real**। `first_word_invalid=1` হলে
প্রথম চার bytes অর্থাৎ slot 0/1 invalid। কোনো row sort/reorder করে timing problem লুকানো হচ্ছে না।
Reboot/source/layout বদলে গেলে notebook থামবে; আলাদা capture আলাদাভাবে বিশ্লেষণ করতে হবে। MCS value
বদলাতে পারে, কিন্তু HT20 LLTF-only buffer-এর shape একই থাকে; MCS distribution-ও নিচে দেখা হবে।

Local RX configuration LLTF-only, এবং observed buffer 128 bytes। Espressif table-এর nominal index order
`0..31, -32..-1` হলেও active/pilot mask এখানে স্বাধীনভাবে calibrate করা হয়নি। তাই 53 retained slots-কে
53 verified usable physical subcarriers বলা হবে না। Zero/constant exclusion একটি session-specific exploratory rule;
ভবিষ্যৎ model-এর feature policy training data ও hardware specification অনুযায়ী স্থির করতে হবে।
""")
code('''
manifest = json.loads((SESSION/"session.json").read_text(encoding="utf-8"))
with (SESSION/"raw.csv").open(newline="", encoding="utf-8") as stream:
    rows = list(csv.DictReader(stream))
assert {row["session_id"] for row in rows} == {SESSION_ID}
assert len({row["boot_id"] for row in rows}) == 1
assert len({row["source_mac"] for row in rows}) == 1
layout_keys = ["csi_len_bytes", "sig_mode", "bandwidth_mhz", "stbc", "secondary_channel", "channel", "frame_type"]
profiles = {tuple(row[key] for key in layout_keys) for row in rows}
assert len(profiles) == 1 and next(iter(profiles)) == ("128", "1", "20", "0", "0", "6", "2"), "Review changed PHY/LTF layout separately."
payloads = [json.loads(row["csi_i8_json"]) for row in rows]
assert all(len(values) == int(row["csi_len_bytes"]) for row, values in zip(rows, payloads))
signed = np.asarray(payloads, dtype=np.int16)
assert signed.shape[1] == 128 and np.all((signed >= -128) & (signed <= 127))
raw_time_us = np.array([int(row["device_time_us"]) for row in rows], dtype=np.int64)
t = (raw_time_us-raw_time_us[0])/1e6
assert np.all(np.diff(t)>0)
sequence = np.array([int(row["rx_callback_seq"]) for row in rows], dtype=np.int64)
sequence_gaps = int(np.maximum(np.diff(sequence)-1,0).sum())
rssi = np.array([int(row["rssi_dbm"]) for row in rows])
amplitude_raw = np.hypot(signed[:,1::2].astype(float), signed[:,0::2].astype(float))
N, K = amplitude_raw.shape
metadata_valid = np.ones((N,K), dtype=bool)
metadata_valid[np.array([bool(int(row["first_word_invalid"])) for row in rows]),:2] = False
invalid_slots = np.flatnonzero(~metadata_valid.all(axis=0)).tolist()
constant_slots = np.flatnonzero(metadata_valid.all(axis=0) & (amplitude_raw.std(axis=0)<=1e-12)).tolist()
zero_slots = np.flatnonzero(metadata_valid.all(axis=0) & np.all(amplitude_raw==0,axis=0)).tolist()
keep = metadata_valid.all(axis=0) & (amplitude_raw.std(axis=0)>1e-12)
slot_ids = np.flatnonzero(keep)
nominal_signed_ids = np.r_[np.arange(32),np.arange(-32,0)]
selected_column = int(np.flatnonzero(slot_ids==SELECTED)[0])
assert all(slot in slot_ids for slot in CONFIG['example_raw_slots'])
feature_values = amplitude_raw[:,keep]
slot_saturation = ((signed[:,0::2]==-128)|(signed[:,0::2]==127)|
                   (signed[:,1::2]==-128)|(signed[:,1::2]==127))
table(["Audit item","Observation"], [
    ["Raw records / slots",f"{N:,} / {K}"], ["Source / boot",f"{rows[0]['source_mac']} / {rows[0]['boot_id']}"],
    ["Metadata-invalid slots",invalid_slots], ["Observed all-zero slots",zero_slots],
    ["Retained provisional features",len(slot_ids)], ["Callback sequence gaps",sequence_gaps],
    ["Signed-byte endpoint hits, retained slots",int(slot_saturation[:,keep].sum())],
    ["MCS counts",str({int(mcs):sum(row['mcs']==mcs for row in rows) for mcs in sorted({r['mcs'] for r in rows})})],
])
fig, axes = plt.subplots(2,1,figsize=(12,6),constrained_layout=True)
image_values = np.where(metadata_valid,amplitude_raw,np.nan)
cmap=plt.colormaps['viridis'].copy(); cmap.set_bad('#CBD0D6')
image=axes[0].pcolormesh(t,np.arange(K),np.ma.masked_invalid(image_values.T),shading='nearest',cmap=cmap,rasterized=True)
fig.colorbar(image,ax=axes[0],label='Raw amplitude')
axes[0].set(xlabel='Receiver time (s)',ylabel='Raw slot',title='Original amplitudes; invalid slots grey, observed zeros retained in this view')
axes[0].grid(False)
axes[1].bar(np.arange(K),amplitude_raw.std(axis=0),color=np.where(keep,'#126A91','#9CA3AF'))
axes[1].set(xlabel='Raw slot',ylabel='Amplitude SD',title='Blue: provisional retained slots; grey: excluded by the documented rule')
finish(fig,'01_layout_and_mask')
''')
md("""
## ৩. Timing, segmentation ও 80 Hz grid

একটি নতুন grid point একটি নতুন Wi-Fi packet নয়। Linear interpolation দুই পাশের observed samples-এর
মধ্যবর্তী amplitude অনুমান করে; হারানো physiological তথ্য ফিরিয়ে আনে না। Nominal 80 Hz বেছে নেওয়া paper/firmware
setting; raw observed rate আলাদাভাবে report করা হচ্ছে। 50 ms-এর বড় gap পেরিয়ে interpolation চলবে না।
Timebase হলো receiver-এর `device_time_us` callback timestamp; এতে software scheduling delay থাকতে পারে।
এটি reference sensor-এর সঙ্গে synchronized time বা exact over-the-air packet timestamp নয়।
""")
code('''
slices = contiguous_slices(t, CONFIG['max_interpolation_gap_s'])
segments=[]
for segment_id, source_slice in enumerate(slices):
    if source_slice.stop-source_slice.start < 2:
        raise ValueError('Isolated packet segment; define a separate exclusion policy before continuing.')
    sampled=resample_contiguous(t[source_slice],feature_values[source_slice],FS,CONFIG['max_interpolation_gap_s'])
    sampled.update(segment_id=segment_id, source_start=source_slice.start, source_stop=source_slice.stop)
    segments.append(sampled)
table(['Segment','Original records','Original span (s)','Uniform samples','Max bracket gap (ms)','Max nearest-sample distance (ms)'],[
    [s['segment_id'],s['source_stop']-s['source_start'],f"{t[s['source_stop']-1]-t[s['source_start']]:.3f}",
     len(s['time_s']),f"{1000*s['source_bracket_gap_s'].max():.3f}",f"{1000*s['nearest_source_distance_s'].max():.3f}"] for s in segments])
observed_rate=(N-1)/(t[-1]-t[0])
relative_jitter_ms=np.abs(np.diff(t)-np.median(np.diff(t)))*1000
chosen=max(segments,key=lambda s:len(s['time_s'])) # Longest segment, independent of reference BPM.
grid=chosen['time_s']; uniform=chosen['values']
table(['Timing item','Value'],[['Observed raw callback rate',f'{observed_rate:.3f} Hz'],
    ['P95 relative jitter',f'{np.percentile(relative_jitter_ms,95):.3f} ms'],
    ['Uniform analysis grid',f'{FS:g} Hz'],['Long gaps / segments',f'{len(slices)-1} / {len(slices)}']])
fig,axes=plt.subplots(2,1,figsize=(12,6),constrained_layout=True)
axes[0].plot(t[1:],np.diff(t)*1000,lw=.55)
axes[0].axhline(1000/FS,color='#BB6524',ls='--',label='Nominal 12.5 ms')
axes[0].axhline(1000*CONFIG['max_interpolation_gap_s'],color='#8457A2',ls=':',label='Segment split above 50 ms')
axes[0].set(xlabel='Receiver time (s)',ylabel='Interarrival (ms)',title='Timing audit before interpolation'); axes[0].legend()
raw_zoom=(t>=10)&(t<=10.5); grid_zoom=(grid>=10)&(grid<=10.5)
axes[1].plot(t[raw_zoom],feature_values[raw_zoom,selected_column],'o-',ms=4,lw=.7,label='Observed samples')
axes[1].plot(grid[grid_zoom],uniform[grid_zoom,selected_column],'x',ms=5,color='#BB6524',label='Interpolated grid values')
axes[1].set(xlabel='Receiver time (s)',ylabel=f'Slot {SELECTED} amplitude',title='Short timing view: actual samples and derived grid values')
axes[1].legend()
finish(fig,'02_timing_and_resampling')
''')
md("""
## ৪. DC removal → Butterworth → Savitzky–Golay

Per-segment mean subtraction স্থির offset বাদ দেয়; সব environmental disturbance দূর করে না।
Butterworth মূল band-এর বাইরের components attenuate করে। Smoothing-এর সময় window 15/80 = **0.1875 s**;
এটি paper-এর 80 Hz condition-এর সঙ্গে সামঞ্জস্যপূর্ণ। Whole segment স্বাধীনভাবে process হবে।

প্রতি প্রান্তে **5 s** বাদ দেওয়া আমাদের provisional edge policy; এতে সব possible artifact নিশ্চয়ই দূর হয়েছে
এমন দাবি নেই। পরে 5 বনাম 8 s edge exclusion-এর peak sensitivity-ও দেখব। কোনো spike clip/remove করা হচ্ছে না।
""")
code('''
sos=butterworth_bandpass_sos(LOW,HIGH,FS,CONFIG['butterworth_prototype_order'])
sg_coefficients=savgol_coefficients(CONFIG['savgol_window_samples'],CONFIG['savgol_polynomial_order'])
for segment in segments:
    values=segment['values']
    segment['dc_mean']=values.mean(axis=0)
    segment['dc_removed']=values-segment['dc_mean']
    segment['bandpassed']=zero_phase_sos(sos,segment['dc_removed'],CONFIG['odd_padding_samples'])
    segment['smoothed']=savgol_smooth(segment['bandpassed'],CONFIG['savgol_window_samples'],CONFIG['savgol_polynomial_order'])
    time=segment['time_s']; edge=CONFIG['edge_exclusion_seconds']
    segment['edge_valid']=(time>=time[0]+edge)&(time<=time[-1]-edge)
assert np.all(np.isfinite(chosen['smoothed']))
valid=chosen['edge_valid']
assert valid.sum()>=int(CONFIG['welch_seconds']*FS), 'Need a longer continuous recording for requested PSD.'
dc=chosen['dc_removed']; bandpassed=chosen['bandpassed']; smoothed=chosen['smoothed']
analysis_time=grid[valid]
table(['Filter item','Value'],[
    ['Prototype / one-pass bandpass / effective forward-backward order','3 / 6 / 12'],
    ['SOS sections / odd padding',f'{len(sos)} / {CONFIG["odd_padding_samples"]} samples per edge'],
    ['Band edges',f'{LOW:g}-{HIGH:g} Hz'],['SG window / degree',f'{len(sg_coefficients)} / {CONFIG["savgol_polynomial_order"]}'],
    ['Edge-valid samples / time span',f'{valid.sum():,} / {analysis_time[0]:.3f}-{analysis_time[-1]:.3f} s'],
    ['DC residual maximum mean',f'{np.max(np.abs(dc.mean(axis=0))):.3e}'],
])
frequency=np.linspace(.01,6,3000)
single_gain=np.abs(sos_response(sos,frequency,FS))
positions=np.arange(len(sg_coefficients))-len(sg_coefficients)//2
sg_gain=np.abs(np.exp(-2j*np.pi*frequency[:,None]*positions/FS)@sg_coefficients)
fig,ax=plt.subplots(figsize=(12,4.5),constrained_layout=True)
ax.plot(frequency,20*np.log10(np.maximum(single_gain,1e-8)),label='One pass: sixth-order bandpass')
ax.plot(frequency,20*np.log10(np.maximum(single_gain**2,1e-8)),label='Forward/backward: squared magnitude')
ax.plot(frequency,20*np.log10(np.maximum(single_gain**2*sg_gain,1e-8)),ls='--',label='Forward/backward + SG')
ax.axvspan(LOW,HIGH,color='#32856A',alpha=.10,label='Paper band: 0.8-2.17 Hz')
ax.set(xlabel='Frequency (Hz)',ylabel='Amplitude gain (dB)',ylim=(-80,3),xlim=(0,6),title='Designed frequency response; passband does not establish a heartbeat source')
ax.legend(loc='lower left')
finish(fig,'03_filter_response')

fig,axes=plt.subplots(4,1,figsize=(12,10),sharex=True,constrained_layout=True)
for ax,values,title in zip(axes,[uniform,dc,bandpassed,smoothed],
    ['Interpolated amplitude','Mean removed','Forward/backward Butterworth','Butterworth + centered Savitzky-Golay']):
    ax.plot(grid,values[:,selected_column],lw=.65)
    ax.axvspan(grid[0],grid[0]+CONFIG['edge_exclusion_seconds'],color='#BB6524',alpha=.14)
    ax.axvspan(grid[-1]-CONFIG['edge_exclusion_seconds'],grid[-1],color='#BB6524',alpha=.14)
    ax.set(ylabel='Amplitude',title=f'Slot {SELECTED}: {title}')
axes[-1].set_xlabel('Receiver time (s)')
finish(fig,'04_full_processing_stages')
''')
code('''
zoom=(grid>=10)&(grid<=20)
fig,axes=plt.subplots(3,1,figsize=(12,7.5),sharex=True,constrained_layout=True)
axes[0].plot(grid[zoom],dc[zoom,selected_column],lw=.8,label='DC-removed'); axes[0].legend()
axes[1].plot(grid[zoom],bandpassed[zoom,selected_column],lw=1,label='Bandpassed',color='#32856A'); axes[1].legend()
axes[2].plot(grid[zoom],bandpassed[zoom,selected_column],lw=1,alpha=.6,label='Before SG')
axes[2].plot(grid[zoom],smoothed[zoom,selected_column],lw=1.1,color='#BB6524',label='After SG'); axes[2].legend(ncol=2)
for ax in axes: ax.set_ylabel('Amplitude')
axes[0].set_title(f'Fixed slot {SELECTED}, same 10-20 s samples; different vertical scales are labeled')
axes[-1].set_xlabel('Receiver time (s)')
finish(fig,'05_filtering_zoom')

fig,axes=plt.subplots(3,2,figsize=(12,8),sharex=True,sharey=True,constrained_layout=True)
for ax,slot in zip(axes.flat,CONFIG['example_raw_slots']):
    column=int(np.flatnonzero(slot_ids==slot)[0])
    ax.plot(grid[zoom],smoothed[zoom,column],lw=1)
    ax.set(title=f'Fixed raw slot {slot}',xlabel='Receiver time (s)',ylabel='Filtered amplitude')
finish(fig,'06_fixed_slot_filtered_traces')
''')
md("""
## ৫. PSD: কোন frequency-তে বেশি শক্তি আছে?

একই edge-valid interval-এর DC-removed, bandpassed ও smoothed data তুলনা করা হচ্ছে। Welch-এর প্রতিটি
segment-এ local mean subtraction, periodic Hann taper ও density scaling আছে। Frequency grid spacing
20 s window-তে **0.05 Hz = 3 BPM**; Hann equivalent noise bandwidth **0.075 Hz = 4.5 BPM**।
এগুলো display/estimator resolution-এর বৈশিষ্ট্য, prediction error নয়। Zero padding বা sub-bin peak fitting করা হয়নি।

প্রতি retained slot-এর dominant peak predetermined paper band-এর মধ্যে `argmax` দিয়ে বের হবে। এটি
একটি **exploratory spectral candidate**, validated HR নয়। এরপরই manual reference annotation load হবে;
processing বা peak selection-এ reference ঢুকছে না।
""")
code('''
nperseg=int(round(CONFIG['welch_seconds']*FS))
psd_by_stage={name:welch_psd(values[valid],FS,nperseg,CONFIG['welch_overlap'])
              for name,values in [('dc_removed',dc),('bandpassed',bandpassed),('smoothed',smoothed)]}
frequencies=psd_by_stage['smoothed']['frequency_hz']
band_mask=(frequencies>=LOW)&(frequencies<=HIGH)
band_frequencies=frequencies[band_mask]
band_density=psd_by_stage['smoothed']['density'][band_mask]
peak_index=np.argmax(band_density,axis=0)
peak_hz=band_frequencies[peak_index]
peak_bpm=60*peak_hz
near_band_edge=(peak_hz-LOW<=FS/nperseg)|(HIGH-peak_hz<=FS/nperseg)
reference=json.loads((SESSION/'manual_reference_summary.json').read_text(encoding='utf-8'))
reference_values=np.asarray(reference['readings_bpm'],dtype=float)
manual_mean=float(reference_values.mean())
psd_info=psd_by_stage['smoothed']
last_psd_start=int(psd_info['segment_starts'][-1])
psd_used_start=float(analysis_time[0]); psd_used_end=float(analysis_time[last_psd_start+nperseg-1])
table(['Spectral item','Value'],[
    ['Manual readings / mean',f'{reference_values.tolist()} / {manual_mean:g} BPM; timestamps unspecified'],
    ['Welch samples / complete windows',f'{nperseg} / {psd_info["segment_count"]}'],
    ['Welch used time range',f'{psd_used_start:.3f}-{psd_used_end:.3f} s; tail shorter than full window is unused'],
    ['Frequency spacing / Hann ENBW',f'{psd_info["frequency_bin_hz"]:.3f} / {psd_info["hann_enbw_hz"]:.3f} Hz'],
    [f'Fixed slot {SELECTED} dominant in-band peak',f'{peak_hz[selected_column]:.3f} Hz = {peak_bpm[selected_column]:.1f} equivalent BPM; unvalidated'],
    ['Peak near band edge?',bool(near_band_edge[selected_column])],
])
fig,axes=plt.subplots(2,1,figsize=(12,7),constrained_layout=True)
for name,label in [('dc_removed','DC-removed'),('bandpassed','Butterworth'),('smoothed','Butterworth + SG')]:
    power=psd_by_stage[name]['density'][:,selected_column]
    axes[0].semilogy(frequencies,np.maximum(power,1e-15),lw=1.2,label=label)
axes[0].axvspan(LOW,HIGH,color='#32856A',alpha=.10)
axes[0].set(xlabel='Frequency (Hz)',ylabel='Amplitude squared / Hz',xlim=(.05,6),title=f'Fixed slot {SELECTED}: matched-data PSD before and after filtering')
axes[0].legend()
axes[1].plot(band_frequencies,band_density[:,selected_column],'o-',ms=3,label='Smoothed-data PSD')
axes[1].axvline(peak_hz[selected_column],color='#126A91',ls=':',label=f'Largest in-band bin: {peak_bpm[selected_column]:.0f} equivalent BPM')
axes[1].axvline(manual_mean/60,color='#BB6524',ls='--',label=f'Manual session mean {manual_mean:g} BPM (unsynchronized)')
axes[1].axvspan(reference_values.min()/60,reference_values.max()/60,color='#BB6524',alpha=.10,label='Reported manual range; not time-aligned')
axes[1].set(xlabel='Frequency (Hz)',ylabel='Amplitude squared / Hz',xlim=(LOW,HIGH),title='Manual readings are context; no accuracy metric is calculated')
axes[1].legend(fontsize=9)
finish(fig,'07_psd_before_after_and_reference')
''')
code('''
relative_db=10*np.log10(np.maximum(band_density/band_density.max(axis=0,keepdims=True),1e-6))
fig,axes=plt.subplots(2,1,figsize=(12,8),constrained_layout=True)
image=axes[0].imshow(relative_db.T,origin='lower',aspect='auto',interpolation='nearest',
                     extent=[band_frequencies[0]*60,band_frequencies[-1]*60,-.5,len(slot_ids)-.5],vmin=-30,vmax=0,cmap='viridis')
ticks=np.arange(0,len(slot_ids),5)
axes[0].set_yticks(ticks,slot_ids[ticks])
axes[0].axvline(manual_mean,color='white',ls='--',lw=1,label='Manual mean, unsynchronized')
axes[0].set(xlabel='Frequency x 60 (equivalent BPM)',ylabel='Retained raw slot',title='Each row scaled to its own PSD maximum for display only')
axes[0].legend(fontsize=9,loc='upper right')
fig.colorbar(image,ax=axes[0],label='Relative spectral power (dB)')
axes[1].scatter(slot_ids,peak_bpm,c=np.where(near_band_edge,'#BB6524','#126A91'),s=26,label='Separate per-slot maxima from the same recording')
axes[1].axhline(manual_mean,color='#BB6524',ls='--',label='Manual mean, unsynchronized')
axes[1].axhspan(reference_values.min(),reference_values.max(),color='#BB6524',alpha=.1)
axes[1].set(xlabel='Raw slot',ylabel='Equivalent BPM; not validated HR',ylim=(LOW*60-3,HIGH*60+3),title='Cross-slot agreement/disagreement; orange dots lie near the filter-band edge')
axes[1].legend(fontsize=9)
finish(fig,'08_cross_slot_spectral_diagnostics')
table(['Raw slot','Nominal signed index','Peak Hz','Equivalent BPM','Near band edge'],[
    [int(slot),int(nominal_signed_ids[slot]),f'{peak_hz[i]:.3f}',f'{peak_bpm[i]:.1f}',bool(near_band_edge[i])] for i,slot in enumerate(slot_ids)])
''')
md("""
## ৬. Autocorrelation ও সময়ভিত্তিক peak stability

ACF হলো signal-এর shifted copy-এর সঙ্গে মিল; zero-lag-এ 1 করে scaled biased ACF ব্যবহার করা হচ্ছে।
Predetermined lag range `1/2.17 .. 1/0.8 s`-এর positive interior local maxima দেখা হবে। উপযুক্ত local maximum
না থাকলে `None` থাকবে—প্রতিটি signal থেকে BPM বানানো হচ্ছে না। Band-pass noise-ও periodic ACF দিতে পারে।

20 s diagnostic windows overlap করে; এগুলো independent samples বা training windows নয়।
Manual mean সব সময়ের true HR এমন অনুমান করা হয়নি।
""")
code('''
lags,acf=normalized_autocorrelation(smoothed[valid,selected_column],FS,2.5)
acf_candidate=acf_peak(lags,acf,LOW,HIGH)
fig,ax=plt.subplots(figsize=(12,4.3),constrained_layout=True)
ax.plot(lags,acf,label='Normalized ACF, fixed slot')
ax.axvspan(1/HIGH,1/LOW,color='#32856A',alpha=.10,label='Predetermined period search range')
ax.axvline(60/manual_mean,color='#BB6524',ls='--',label='Period equivalent of manual mean; unsynchronized')
if acf_candidate is not None:
    ax.scatter([acf_candidate['lag_s']],[acf_candidate['acf']],s=50,zorder=3,label=f"Interior ACF maximum: {acf_candidate['equivalent_bpm']:.1f} equivalent BPM")
ax.set(xlabel='Lag (s)',ylabel='ACF / zero-lag ACF',title=f'Autocorrelation, fixed slot {SELECTED}; not independent heartbeat confirmation',xlim=(0,2.5))
ax.legend(fontsize=9)
finish(fig,'09_autocorrelation')
print('Exploratory ACF candidate:',acf_candidate)

window_observations=[]
for start in psd_info['segment_starts']:
    start=int(start)
    piece=smoothed[valid,selected_column][start:start+nperseg]
    periodogram=welch_psd(piece,FS,nperseg,0)
    candidate=float(band_frequencies[np.argmax(periodogram['density'][band_mask])])
    window_observations.append({'start_s':float(analysis_time[start]),'end_s':float(analysis_time[start+nperseg-1]),
        'centre_s':float((analysis_time[start]+analysis_time[start+nperseg-1])/2),'peak_hz':candidate,'equivalent_bpm':60*candidate})
fig,ax=plt.subplots(figsize=(12,4),constrained_layout=True)
ax.plot([w['centre_s'] for w in window_observations],[w['equivalent_bpm'] for w in window_observations],'o-',label='Fixed-slot spectral maximum per 20 s window')
ax.axhline(manual_mean,color='#BB6524',ls='--',label='Manual session mean; not a window label')
ax.set(xlabel='Window centre, receiver time (s)',ylabel='Equivalent BPM; unvalidated',ylim=(LOW*60-3,HIGH*60+3),title='Temporal consistency check; overlapping windows are dependent')
ax.legend(fontsize=9)
finish(fig,'10_diagnostic_window_stability')
table(['Start (s)','End (s)','In-band peak (Hz)','Equivalent BPM'],[[f"{w['start_s']:.3f}",f"{w['end_s']:.3f}",f"{w['peak_hz']:.3f}",f"{w['equivalent_bpm']:.1f}"] for w in window_observations])
''')
md("""
## ৭. Filter নিজেই rhythmic-looking output দিতে পারে

নিচের data fixed random seed দিয়ে তৈরি **simulated white noise**; এটি ESP32 recording বা empty-room
control নয়। একই band-pass-এর পর noise-এর শক্তিও একটি সরু frequency band-এ চলে আসে।
এই illustration দেখায় কেন filtered waveform/PSD peak একাই heartbeat-এর প্রমাণ হয় না।
""")
code('''
rng=np.random.default_rng(20261029)
simulated_noise=rng.normal(size=len(grid))
simulated_filtered=savgol_smooth(zero_phase_sos(sos,simulated_noise-simulated_noise.mean(),CONFIG['odd_padding_samples']),
                                  CONFIG['savgol_window_samples'],CONFIG['savgol_polynomial_order'])
fig,axes=plt.subplots(2,1,figsize=(12,5.5),sharex=True,constrained_layout=True)
axes[0].plot(grid[zoom],simulated_noise[zoom],lw=.65,color='#6B7280')
axes[0].set(ylabel='Simulated input (a.u.)',title='Simulated white noise: no heartbeat source exists in this input')
axes[1].plot(grid[zoom],simulated_filtered[zoom],lw=1,color='#8457A2')
axes[1].set(xlabel='Time (s)',ylabel='Filtered noise (a.u.)',title='Same Butterworth + SG: rhythmic-looking variation can still appear')
finish(fig,'11_simulated_noise_control')

edge_sensitivity=[]
for edge_seconds in [5.,8.]:
    edge_keep=(grid>=grid[0]+edge_seconds)&(grid<=grid[-1]-edge_seconds)
    estimate=welch_psd(smoothed[edge_keep,selected_column],FS,nperseg,CONFIG['welch_overlap'])
    candidate=float(band_frequencies[np.argmax(estimate['density'][band_mask])])
    edge_sensitivity.append({'edge_seconds':edge_seconds,'retained_samples':int(edge_keep.sum()),
        'welch_windows':estimate['segment_count'],'equivalent_bpm':60*candidate})
sg_change=100*np.sqrt(np.mean((smoothed[valid]-bandpassed[valid])**2,axis=0))/np.sqrt(np.mean(bandpassed[valid]**2,axis=0))
table(['Edge excluded per side (s)','Retained grid samples','Complete Welch windows','Fixed-slot equivalent BPM'],[
    [e['edge_seconds'],e['retained_samples'],e['welch_windows'],f"{e['equivalent_bpm']:.1f}"] for e in edge_sensitivity])
print(f'SG RMS change relative to Butterworth output, fixed slot {SELECTED}: {sg_change[selected_column]:.4f}%')
print('Changing edge exclusion also changes PSD time coverage; this is a sensitivity check, not an artifact-free guarantee.')
''')
md("""
## ৮. Derived files, provenance ও এই session-এর findings

প্রতি segment-এর NPZ-তে uniform time, raw slot IDs, DC mean, প্রতিটি processing stage, interpolation support ও
edge-valid mask আছে। CSV-তে time, segment, edge flag এবং smoothed feature columns আছে। Edge-invalid rows
ফাইলে রাখা হয়েছে ও flag দেওয়া আছে; diagnostics-এ সেগুলো বাদ গেছে। **কোনো BPM label column নেই**।
Configuration/source hashes ও numerical checks JSON report-এ থাকবে। Raw folder-এর কোনো file লেখা হবে না।
""")
code('''
for segment in segments:
    prefix=f"segment_{segment['segment_id']:03d}"
    np.savez_compressed(OUT_DIR/(prefix+'.npz'),time_s=segment['time_s'],raw_slot_ids=slot_ids,
        nominal_signed_index=nominal_signed_ids[slot_ids],uniform_amplitude=segment['values'],
        dc_mean=segment['dc_mean'],dc_removed=segment['dc_removed'],bandpassed=segment['bandpassed'],
        smoothed=segment['smoothed'],edge_valid=segment['edge_valid'],
        left_source_row=segment['left_source_index']+segment['source_start'],
        right_source_row=segment['right_source_index']+segment['source_start'],
        nearest_source_distance_s=segment['nearest_source_distance_s'],source_bracket_gap_s=segment['source_bracket_gap_s'])
    with (OUT_DIR/(prefix+'_smoothed.csv')).open('w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream)
        writer.writerow(['session_id','segment_id','receiver_time_s','edge_valid']+[f'raw_slot_{slot:02d}_smoothed' for slot in slot_ids])
        for i,time in enumerate(segment['time_s']):
            writer.writerow([SESSION_ID,segment['segment_id'],f'{time:.9f}',int(segment['edge_valid'][i])]+
                            [f'{value:.12g}' for value in segment['smoothed'][i]])

metrics={
    'session_id':SESSION_ID,'run_id':RUN_ID,'scope':'offline preprocessing and exploratory periodicity only',
    'config':CONFIG,'config_hash_sha256':configuration_hash,'input_sha256':input_hashes,'dsp_sha256':dsp_hash,
    'created_utc':datetime.now(timezone.utc).isoformat(),'python':platform.python_version(),
    'numpy':np.__version__,'matplotlib':matplotlib.__version__,'numerical_checks':numerical_checks,
    'implementation_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
        ['preprocessing/__init__.py','preprocessing/dsp.py','preprocessing/test_dsp.py','notebooks/build_preprocessing.py','notebooks/notebook_runtime.py']},
    'raw_records':N,'observed_raw_csi_rate_hz':observed_rate,'segment_count':len(segments),
    'invalid_slots':invalid_slots,'constant_slots':constant_slots,'observed_zero_slots':zero_slots,
    'retained_raw_slot_ids':slot_ids.tolist(),'feature_mask_status':'provisional; not calibrated physical active-subcarrier mask',
    'nominal_signed_indices':nominal_signed_ids[slot_ids].tolist(),
    'uniform_samples_per_segment':[len(s['time_s']) for s in segments],
    'edge_valid_samples_per_segment':[int(s['edge_valid'].sum()) for s in segments],
    'analysis_segment_id':chosen['segment_id'],'analysis_valid_time_range_s':[float(analysis_time[0]),float(analysis_time[-1])],
    'welch_windows':psd_info['segment_count'],'welch_used_time_range_s':[psd_used_start,psd_used_end],
    'frequency_bin_hz':psd_info['frequency_bin_hz'],'hann_enbw_hz':psd_info['hann_enbw_hz'],
    'fixed_slot':SELECTED,'fixed_slot_spectral_peak_hz':float(peak_hz[selected_column]),
    'fixed_slot_spectral_equivalent_bpm':float(peak_bpm[selected_column]),
    'fixed_slot_near_band_edge':bool(near_band_edge[selected_column]),'fixed_slot_acf_candidate':acf_candidate,
    'fixed_slot_psd_acf_candidate_difference_bpm':None if acf_candidate is None else float(abs(peak_bpm[selected_column]-acf_candidate['equivalent_bpm'])),
    'per_slot_spectral_equivalent_bpm':peak_bpm.tolist(),'edge_sensitivity':edge_sensitivity,
    'diagnostic_window_candidates':window_observations,'fixed_slot_sg_rms_change_percent':float(sg_change[selected_column]),
    'manual_readings_bpm':reference_values.tolist(),'manual_session_reference_mean_bpm':manual_mean,
    'reference_synchronized':False,'validated_heart_rate_estimate_available':False,
    'accuracy_metrics_computed':False,'training_labels_created':False,'model_trained':False,
    'limitations':['Single seated session','No empty-room control','Reference timestamps unavailable',
                   'Active/pilot feature mask not independently calibrated','Offline noncausal filtering',
                   'Band-limited noise and movement can produce spectral/ACF peaks'],
}
(OUT_DIR/'processing_report.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT_DIR/'spectral_candidates.csv').open('w',newline='',encoding='utf-8') as stream:
    writer=csv.writer(stream)
    writer.writerow(['raw_slot','nominal_signed_index','in_band_peak_hz','equivalent_bpm_unvalidated','near_band_edge'])
    for i,slot in enumerate(slot_ids): writer.writerow([slot,nominal_signed_ids[slot],peak_hz[i],peak_bpm[i],bool(near_band_edge[i])])

observations=[
    f"{N:,} original records থেকে {len(segments)} continuous segment; {len(slot_ids)} provisional varying feature রাখা হয়েছে।",
    f"80 Hz interpolation grid-এ {len(grid):,} points; এগুলো original packet count নয়। Edge-valid diagnostic points {int(valid.sum()):,}।",
    f"Fixed raw slot {SELECTED}-এর Welch in-band maximum {peak_hz[selected_column]:.3f} Hz, অর্থাৎ {peak_bpm[selected_column]:.1f} equivalent BPM। এটি reference থেকে স্বাধীন spectral candidate, validated HR নয়।",
    f"সব provisional slot-এর spectral candidate range {peak_bpm.min():.1f}–{peak_bpm.max():.1f} equivalent BPM; feature channels independent repetitions নয়।",
    (f"Fixed-slot ACF local maximum {acf_candidate['lag_s']:.4f} s ({acf_candidate['equivalent_bpm']:.1f} equivalent BPM)। Bandpass-induced periodicity-ও এই ফল দিতে পারে।" if acf_candidate else "Predetermined period range-এ কোনো positive interior ACF maximum পাওয়া যায়নি।"),
    (f"এই fixed slot-এ PSD ও ACF candidates-এর পার্থক্য {abs(peak_bpm[selected_column]-acf_candidate['equivalent_bpm']):.1f} equivalent BPM; দুই diagnostic-কে একই heart-rate estimate বলা যাচ্ছে না।" if acf_candidate else "ACF থেকে supporting period পাওয়া যায়নি; PSD maximum একা একটি নিশ্চিত HR estimate নয়।"),
    "20 s overlapping diagnostic windows-এর spectral candidates: "+", ".join(f"{w['equivalent_bpm']:.1f}" for w in window_observations)+" equivalent BPM। এই পরিবর্তন true HR variation বলে নিশ্চিত করা হয়নি।",
    f"Manual reference mean {manual_mean:g} BPM; reading times না থাকায় MAE/accuracy বা প্রতিটি window-এর true BPM গণনা করা হয়নি।",
    "Simulated noise-ও একই filter-এর পরে rhythmic-looking output দেয়; তাই waveform সুন্দর দেখানো একা heartbeat detection-এর প্রমাণ নয়।",
]
display(Markdown('\\n\\n'.join(f'{i+1}. {value}' for i,value in enumerate(observations))))
print('Derived data:',OUT_DIR.relative_to(ROOT))
print('Figures:',FIG_DIR.relative_to(ROOT))
''')
md("""
## পরের সিদ্ধান্ত

এই notebook-এর সিদ্ধান্ত হবে **preprocessing pipeline চালু এবং periodicity diagnostics পাওয়া গেছে**।
বর্তমান result দিয়ে Pulse-Fi-এর published accuracy reproduce হয়েছে বলা যাবে না।

পরের recording-এ একই geometry-তে empty-room বনাম seated condition, repeat sessions, measured distance/height,
এবং সময়সহ reference readings লাগবে। একই fixed pipeline দিয়ে সব condition process করতে হবে। এরপর session/person
ধরে split, windowing ও per-window normalization নির্ধারণ করে synchronized labels থাকলে model training হবে।
একটি recording-এর overlapping windows আলাদা independent experiments নয়। এই exploratory features/peaks-কে
নিজেদের ground-truth labels বানিয়ে accuracy মাপা হবে না।

VS Code/Jupyter-এ `.venv` kernel বেছে **Run All** করুন। Saved outputs-ও সরাসরি দেখা যায়। Notebook থেকে project-এর
`preprocessing/dsp.py` import হয়, তাই project folder ও original session সঙ্গে রাখতে হবে। Optional Jupyter dependency
ছাড়াও builder সব Python cell bodies চালিয়ে HTML/Markdown/Matplotlib output সংরক্ষণ করেছে; execution method metadata-তে আছে।
""")
code('''
for name,expected_hash in input_hashes.items():
    assert hashlib.sha256((SESSION/name).read_bytes()).hexdigest()==expected_hash, f'Input changed: {name}'
assert all(np.isfinite(s['smoothed']).all() for s in segments)
assert not metrics['training_labels_created'] and not metrics['validated_heart_rate_estimate_available']
print('Verified: all input files unchanged; all processed values finite; no synchronized labels or validated HR claim.')
''')

builder.execute_and_save(ROOT/'notebooks/02_csi_preprocessing.ipynb', ROOT,
                         {"session_id": "20261028T152555Z_7fe9ef90", "scope": "offline preprocessing and periodicity diagnostics"})
