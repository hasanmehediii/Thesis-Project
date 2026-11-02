# Preprocessing

For the current ten-trial experiment, see [04_ten_trials_preprocessing.ipynb](../notebooks/04_ten_trials_preprocessing.ipynb) and [its run instructions](../notebooks/README.md). Multi-trial orchestration is in `notebooks/trial_analysis.py`; it reuses `dsp.py`, preserves each session/segment, exports stage arrays and normalized windows, and keeps manual reference values separate from synchronized labels. Run its signal/gap checks with `python -m unittest preprocessing.test_trial_analysis -v`.

বর্তমান offline pipeline: layout-aware signed-byte decode → provisional validity/constant mask → amplitude → timing segmentation ও 80 Hz linear interpolation → per-segment DC removal → Butterworth band-pass → Savitzky–Golay smoothing → edge mask → PSD/ACF diagnostics।

নিজস্ব implementation [dsp.py](dsp.py)-তে; mathematical checks [test_dsp.py](test_dsp.py)-তে। [02_csi_preprocessing.ipynb](../notebooks/02_csi_preprocessing.ipynb)-এ প্রতিটি ধাপের before/after plot এবং বাংলায় findings আছে। NumPy ও Matplotlib আগের collection environment-এই আছে; processing চালাতে নতুন dependency লাগে না।

Pulse-Fi root থেকে:

```powershell
.\.venv\Scripts\python.exe -m unittest preprocessing.test_dsp -v
.\.venv\Scripts\python.exe .\notebooks\build_preprocessing.py
```

বর্তমান recording-এর 128-byte HT20 LLTF-only layout guard করা আছে। প্রথম দুই metadata-invalid slot এবং capture-এ constant slots বাদ দেওয়া হয়েছে; retained slots এখনো provisional features। এই mask-কে verified active/pilot subcarrier policy বলা হচ্ছে না।

50 ms-এর বড় gap-এ segment split হয়; reboot/layout/source পরিবর্তনে notebook থামে। একই session ও segment-এর বাইরে filter state যায় না। Forward/backward SOS noncausal; প্রতি প্রান্তে 5 s diagnostic exclusion একটি provisional choice। Paper-এর prototype order 3 থেকে one-pass bandpass order 6 এবং forward/backward effective order 12 হয়। Band 0.8–2.17 Hz, SG window 15/order 3; [paper evidence ও implementation choices](../docs/PAPER_FACTS.md) দেখুন।

`data/processed/<session>/paper_offline_v1_<hash>/`-এ প্রতি segment-এর stage arrays NPZ, smoothed CSV, spectral candidates CSV এবং JSON report লেখা হয়। Raw data ও source metadata অপরিবর্তিত থাকে। Output-এ timestamps, raw slot IDs, interpolation support, edge mask ও configuration/code hashes থাকে; BPM training label থাকে না।

Windowing, training normalization ও synchronized reference alignment পরবর্তী ধাপ। PSD peak বা ACF period এখন exploratory candidate; validated heart-rate estimate নয়। Numerical choices ও সম্পূর্ণ proposed algorithm: [architecture](../docs/ARCHITECTURE_BN.md)।
