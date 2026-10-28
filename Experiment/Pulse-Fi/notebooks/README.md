# Pulse-Fi notebooks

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
