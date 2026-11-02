# Pulse-Fi notebooks

## Current experiment: ten trials at 82.5 cm (2 November 2026)

For new firmware 0.4.0 captures, the reusable loader also supports legacy OFDM
LLTF data and refuses to join acquisition epochs. The saved notebooks below
describe the original HT20 baseline. Keep new-firmware experiments in their
separate output root and create/select their manifest explicitly; see the
[firmware guide](../docs/FIRMWARE_0_4_0.md).

Open these notebooks for the **current selected recordings**, including the repeated trials:

1. [03_ten_trials_raw_analysis.ipynb](03_ten_trials_raw_analysis.ipynb): integrity checks, packet/PHY audit, slot validity, RSSI, amplitude profiles, all-trial heatmaps, timing gaps, and condition/receiver-boot comparisons.
2. [04_ten_trials_preprocessing.ipynb](04_ten_trials_preprocessing.ipynb): gap-aware 80 Hz resampling, DC removal, Butterworth/SG stages, control comparisons, PSD/ACF candidates, gap-policy sensitivity, and normalized window exports.

Both contain executed cells and saved figures/tables. You can read saved outputs without connected ESP32s or a running kernel. From the Pulse-Fi directory, regenerate both with the existing environment:

```powershell
.\.venv\Scripts\python.exe notebooks\build_trial_notebooks.py
```

This builder executes all notebook Python cells locally using the project's display adapters; no Jupyter download is needed. Interactive reruns in VS Code/Jupyter require the optional kernel packages in `requirements-notebook.txt` and the project `.venv` kernel. The notebooks contain ordinary Python/IPython cell sources.

Inputs come from `data/dataset_manifest.json`, rather than a wildcard over CSV copies. Original CSVs and reference/quality metadata are checked by SHA-256 before and after execution. Derived arrays, configuration/code hashes, spectra, window manifests and findings go to `data/processed/ten_trials_offline_v1_<hash>/`; `artifacts/reports/ten_trials_20261102/latest_processing.json` identifies the latest output. Figure PNGs are also saved under `artifacts/figures/`.

The 50 ms primary gap rule yields 44 ten-second, 19 twenty-second, and 8 thirty-second overlapping windows; none of the 30-second windows are seated. Manual seated BPM stays explicitly unsynchronized, and empty-link references stay missing. The strongest spectral candidates do not consistently match the manual values; this is acquisition/preprocessing progress, not validated heartbeat recovery. See [findings](../docs/TEN_TRIAL_FINDINGS_20261102.md).

The earlier notebooks below use the **28 October session**, not the ten-trial dataset.

## Earlier single-session notebooks

1. [01_raw_csi_exploration.ipynb](01_raw_csi_exploration.ipynb): original data ও collection quality দেখা।
2. [02_csi_preprocessing.ipynb](02_csi_preprocessing.ipynb): resampling, DC removal, Butterworth ও Savitzky–Golay-এর before/after plots, PSD, autocorrelation, edge sensitivity এবং simulated-noise illustration। ৮৯ BPM কেবল unsynchronized manual reference; validated HR prediction নয়।

দুই notebook-এই saved plots আছে; এগুলো দেখতে ESP32 connection বা running kernel লাগে না। নতুন preprocessing notebook-এর সব cell project Python-এ execute করা হয়েছে। Processing/math implementation ও checks `preprocessing/`-এ আছে।

বর্তমান collection environment দিয়েই দ্বিতীয় notebook-এর outputs আবার তৈরি করুন:

```powershell
.\.venv\Scripts\python.exe .\notebooks\build_preprocessing.py
```

Derived NPZ/CSV/report `data/processed/<session>/paper_offline_v1_<hash>/`-এ, figures `artifacts/figures/preprocessing_<session>_<hash>/`-এ যায়। All stages ও edge-valid flags রাখা আছে; original CSV overwrite হয় না। Session, boot, source ও layout বদলালে notebook review প্রয়োজন।

[01_raw_csi_exploration.ipynb](01_raw_csi_exploration.ipynb) খুলুন। এতে ২৮ অক্টোবরের seated 60 s session `20261028T152555Z_7fe9ef90` এবং আপনার দেওয়া pulse readings `89, 84, 90, 93, 91, 87` ব্যবহার করা হয়েছে। Arithmetic mean **89 BPM**; exact reading times নেই, তাই এটি session-level manual reference।

Notebook-এ manual readings, raw complex components/amplitude, সব raw slot-এর heatmap, fixed-slot traces, RSSI, distributions, packet timing এবং device counters দেখা যায়। Markdown ব্যাখ্যা বাংলায়, chart labels ইংরেজিতে। Saved outputs দেখতে hardware বা kernel চালানো লাগে না।

Jupyter/VS Code-এ cells আবার চালাতে optional notebook dependencies নিচের command দিয়ে install করে **Select Kernel → Python Environments → `Experiment/Pulse-Fi/.venv/Scripts/python.exe`**, তারপর **Run All** বাছুন। Notebook, `preprocessing/` এবং local `data/raw/20261028T152555Z_7fe9ef90/` একই project-এ থাকতে হবে। Optional kernel packages এই environment-এ এখনো install হয়নি; builder command-এ এগুলো প্রয়োজন হয় না।

নতুন environment-এ dependencies লাগলে project root থেকে:

```powershell
# Project-এর Python/uv ব্যবহার করুন; system Python নয়।
uv pip install --python .venv\Scripts\python.exe -r requirements-notebook.txt
```

মূল input `raw.csv` পরিবর্তন করা হয় না; শুরু ও শেষে SHA-256 যাচাই আছে। Figures ও calculated metrics `artifacts/figures/raw_exploration_20261028T152555Z_7fe9ef90/`-এও লেখা হয়। আগের single-reading `manual_reference.csv` historical record; ছয়টি reading-এর বর্তমান source হলো `manual_reference_summary.json`।

Notebook-এর saved outputs project Python-এ সব code cell চালিয়ে তৈরি। শুধু HTML/Markdown ও Matplotlib display hooks স্থানীয়ভাবে ব্যবহার করা হয়েছে, কারণ optional notebook dependency download সম্পূর্ণ হয়নি। সাধারণ Jupyter cell source অক্ষত আছে। Jupyter ছাড়াও existing collection environment দিয়ে outputs আবার তৈরি করা যায়:

```powershell
.\.venv\Scripts\python.exe .\notebooks\build_raw_exploration.py
```

প্রথম notebook-টি raw exploration: সেখানে filtering, smoothing, resampling, normalization, FFT, heart-rate prediction বা training করা হয়নি। দ্বিতীয় notebook-এ offline preprocessing ও periodicity diagnostics আছে; training/model prediction নেই। Plot-এর raw slot index byte-pair position; retained feature count verified usable-subcarrier count নয়।
