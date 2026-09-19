# Run the complete ESP32 CSI experiment

The firmware and Python pipeline now cover:

```text
TX ESP32 -> Wi-Fi -> RX ESP32 -> USB serial -> labelled raw recordings
  -> validation -> amplitude -> noise reduction -> time windows -> features
  -> Random Forest -> held-out evaluation -> saved model -> live predictions
```

The first task is **EMPTY versus WALKING**. A seated or motionless person is not an empty room, but this two-class model has never learned that distinction. Do not call its output general human-presence detection yet.

## 1. What you still need

- Two classic ESP32-WROOM-32 development boards and two data-capable USB cables.
- The [TX/RX firmware](esp32/README.md) flashed with ESP-IDF v5.4.2.
- Both boards powered and fixed about 2 metres apart; receiver attached to the laptop.
- Python 3.11 or newer and the packages below. CPU is enough; no GPU or PyTorch is needed.
- Your own labelled recordings. Code and synthetic data cannot substitute for real measurements.

You do not need to write another program before starting. Everything below runs from the `Experiment` folder, in PowerShell. Replace COM6 with your receiver's actual port.

## 2. Install Python packages

```powershell
cd D:\Human-Detection-with-WiFi\Experiment
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m csi --help
```

An environment was created and dependencies installed during development. If `.venv` already works, skip its creation. On this laptop the Store Python launcher failed, so the working interpreter was used directly:

```powershell
& 'C:\Users\HP\AppData\Local\Programs\Python\Python314\python.exe' -m venv .venv
```

No environment activation is needed when calling `.venv\Scripts\python.exe` explicitly. For reproducing the tested Python 3.14 environment, `requirements-tested.txt` records exact package versions. Model bundles also record the installed versions; retain the same environment for prediction.

## 3. Check the software without hardware

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m csi demo --output demo-output/check01
```

This generates artificial empty/walking signals, processes them, trains a model and exports plots. **Any demo accuracy is synthetic and must not appear as a thesis result.** The live command refuses synthetic models. Every output directory must be new; use `check02` when repeating the demo.

Replay the synthetic recording to check prediction loading:

```powershell
.\.venv\Scripts\python.exe -m csi predict --model demo-output/check01/model/model.joblib --replay demo-output/check01/raw/demo_0_walking/raw.txt
```

## 4. Record real labelled CSI

First close `idf.py monitor` or any serial monitor using the receiver. Only one program can own that COM port.

```powershell
.\.venv\Scripts\python.exe -m csi ports
```

Collect both labels in each session. A session means one acquisition visit/run under the same setup, not a random label attached to a clip. All recordings cut from one continuous acquisition must retain the same session ID. Use separate sessions over time for a useful test, ideally across days; never rename nearby slices into different sessions merely to satisfy the split.

For the first session:

```powershell
.\.venv\Scripts\python.exe -m csi collect --port COM6 --recording empty_01 --session session01 --label empty --room bedroom --distance 2 --seconds 60 --delay 15 --notes "Fixed boards; door closed; no people"
.\.venv\Scripts\python.exe -m csi collect --port COM6 --recording walking_01 --session session01 --label walking --room bedroom --distance 2 --person P01 --seconds 60 --delay 15 --notes "Normal walking between boards"
```

Run these separately. The 15-second delay gives you time to leave the room for EMPTY or begin walking for WALKING. Have the laptop outside the sensing area or use a longer delay if needed. Keep the label true throughout each recording. Avoid touching the boards, opening doors, or changing fan/furniture settings between labels.

Repeat for `session02` through `session05`, changing recording names to `empty_02`, `walking_02`, etc. Start with **five independent sessions × two classes × 60 seconds**. The code requires at least three sessions per class; five is a small baseline, not a strong research dataset. Collect more sessions, people and rooms for thesis evaluation. Balance both labels across conditions so room/day does not identify the class.

Each recording creates:

```text
data/raw/empty_01/
    raw.txt           original serial lines, including diagnostic logs
    metadata.json     label, session, room, person, distance, timing, rate, status
```

Existing recordings are never overwritten. Ctrl+C preserves partial data with status `interrupted`; failed recordings get status `failed`. Move their entire folders outside `data/raw` and recollect before preparing a dataset. Do not mark broken recordings complete to bypass checks.

The console and metadata show actual received rate. With this firmware expect near 50 Hz; that is not guaranteed. No valid CSI for 10 seconds at startup causes an error. If the RX resets during a recording, recollect. Raw bytes are untouched by filtering.

## 5. Inspect noise reduction

```powershell
.\.venv\Scripts\python.exe -m csi plot --recording data/raw/empty_01 --output results/empty_01.png
.\.venv\Scripts\python.exe -m csi plot --recording data/raw/walking_01 --output results/walking_01.png
```

Open these PNGs. They show mean amplitude before/after filtering and within-window motion. More variation during walking is plausible, but a graph is not evidence of classification accuracy by itself.

The shared preprocessing in `csi/core.py` does this:

1. Parse this repository's 9-field CSI CSV; ignore ordinary logs and count malformed CSI rows. The old logger's single timestamp prefix is also accepted, but dataset preparation additionally needs the recording metadata created by `collect`.
2. Require exactly 128 signed bytes from the LLTF-only, HT20 firmware. Interpret imaginary/real pairs using floating-point arithmetic.
3. Keep LLTF subcarriers -26 through -1 and +2 through +26: **51 complex entries**. Always omit the first two complex entries, DC and guard bins so hardware-invalid bytes cannot change the feature layout.
4. Form non-overlapping **2-second windows in receiver time**. Require at least 80 of the expected 100 packets. Reject windows with a gap over 150 ms or increasing receiver-drop counters. Reject dataset recordings with reset/reordered timestamps or a wrong channel.
5. Interpolate short gaps onto a 50 Hz grid. Boundary extension is limited by the same gap test. Never interpolate across long outages.
6. Apply a **3-sample temporal median filter** for isolated spikes, followed by a **fourth-order 8 Hz Butterworth low-pass filter**. Each window initializes the filter from its first amplitude, avoiding a zero-start transient.
7. Extract amplitude statistics, temporal variation, first-difference statistics, motion RMS, relative motion and RSSI statistics: 11 features total. Session, timestamps and recording IDs are never model inputs.

These are starting parameters for walking, not a promise to remove all noise. Filtering can also remove useful movement; receiver gain changes and environmental interference remain possible. No phase calibration, hardware gain calibration or empty-room baseline subtraction is performed. Plot your actual data before deciding these defaults are suitable.

All filtering uses only the current completed window. Live prediction buffers that same window, so it uses exactly the training transformation. Filters reset at window boundaries; the plot marks the boundaries with breaks. A final window without a closing timestamp is discarded conservatively, so a 60-second file typically yields about 29 complete windows.

## 6. Prepare the dataset

```powershell
.\.venv\Scripts\python.exe -m csi prepare --raw data/raw --output data/processed/run01
```

Outputs:

| File | Purpose |
|---|---|
| `features.csv` | One row per accepted window, plus label and session |
| `quality.json` | Per-recording packet counts, rejection reasons and signal-file mapping |
| `dataset.json` | Preprocessing settings, subcarrier indices, metadata, raw-file hashes and package versions |
| `signals/recording_XXXX.npz` | Receiver times, resampled and cleaned amplitude arrays for accepted windows |

Read `quality.json` before training. Many malformed rows, rejected windows or low received rate are acquisition problems to investigate. Firmware `dropped` tracks receiver-side drops, not over-the-air packet loss. Duplicate raw files are rejected to discourage accidental leakage.

To inspect a saved signal file:

```python
import numpy as np
data = np.load("data/processed/run01/signals/recording_0000.npz")
print(data["cleaned"].shape)  # (accepted windows, 100 time samples, 51 subcarriers)
print(data["bins"])          # original LLTF buffer indices
```

If you changed the TX to 25 packets/sec, use `--sample-rate 25 --cutoff 5` on both `prepare` and `plot`. If you changed channel, pass `--channel` to `collect`, `prepare` and `plot`. The model saves preprocessing settings and live prediction uses those settings automatically. Retrain after configuration changes.

For investigating filter strength, `--median 1` disables the median stage; `--cutoff` changes the low-pass cutoff. Use a fresh output folder for each experiment. Choose settings using training/development sessions, keeping final test sessions untouched.

## 7. Train and evaluate

Reserve session05 before inspecting model results:

```powershell
.\.venv\Scripts\python.exe -m csi train --dataset data/processed/run01 --output models/run01 --test-session session05
```

The Random Forest trains on all other sessions. Without `--test-session`, the code chooses a deterministic grouped 25% holdout that contains both classes; that proportion refers to sessions, not windows. Repeat `--test-session` to reserve several sessions. No session can appear on both sides. Automatic selection checks only class coverage, never model accuracy.

Outputs in `models/run01`:

- `model.joblib`: classifier, preprocessing settings, feature order and package versions.
- `metrics.json`: accuracy, per-class precision/recall/F1, confusion matrix, walking TPR, empty FPR and exact split.
- `confusion_matrix.png`: visual evaluation on held-out windows.
- `test_predictions.csv`: each held-out window's label, prediction and class scores.
- `split.csv`: audit of which windows/recordings/sessions went into training versus test.
- `feature_importance.csv`: model feature importances; these are descriptive, not causal evidence.
- `dataset.json`: copy of dataset provenance.

Reported metrics are **window-level**. Test windows within a session are correlated; hundreds of windows are not hundreds of independent experiments. A single held-out session is a first demonstration. For a thesis, extend evaluation to multiple held-out sessions, days, people and rooms, and report variation across them. Repeatedly tuning against session05 would turn it into development data; collect fresh final test sessions afterward.

## 8. Predict from live CSI

Close the serial monitor and logger, leave TX and RX powered, then run:

```powershell
.\.venv\Scripts\python.exe -m csi predict --port COM6 --model models/run01/model.joblib
```

After a complete window, output is similar to:

```text
24.02s EMPTY score=0.810
26.02s WALKING score=0.760
28.02s UNCERTAIN score=0.580
UNKNOWN: poor signal window (long_gap)
```

These numbers are illustrative. Scores are **uncalibrated Random Forest class scores**, not guaranteed probabilities of a person being present. Default threshold is 0.65; below that the output is `UNCERTAIN`. Thresholding applies to live/replay output, while training metrics use the classifier's usual highest-score class. Report this distinction if using thresholded results in your thesis.

No valid CSI for 3 seconds prints `UNKNOWN` and clears pending data. Bad windows also print `UNKNOWN`. Predictions arrive about every 2 seconds, with a window's worth of buffering delay. Ctrl+C stops the program.

Replay an existing raw recording without connecting hardware:

```powershell
.\.venv\Scripts\python.exe -m csi predict --model models/run01/model.joblib --replay data/raw/walking_05/raw.txt
```

Replay runs as fast as possible. Use it to debug processing, not to claim live timing. Load only `.joblib` files from your own trusted training runs, since this format can execute Python during loading.

## 9. Code map and next research steps

| File | Responsibility |
|---|---|
| `esp32/transmitter/main/main.c` | Send measurement packets |
| `esp32/receiver/main/main.c` | Queue CSI and write USB CSV |
| `csi/core.py` | Parser, subcarriers, quality gates, windows, filters and features |
| `csi/workflows.py` | Dataset export, split, training, evaluation, plots and synthetic fixture |
| `csi/__main__.py` | Command-line collection, live/replay inference and workflow commands |
| `tests/test_pipeline.py` | Parsing, filtering, timing, leakage and end-to-end regression tests |

First establish that empty/walking works on held-out real sessions. Then collect sitting/standing examples to extend presence detection, or introduce unseen rooms/people for the robustness question in the original experiment guide. Those extensions need new labels and evaluation design; they are not supplied by the current two-class model.

Data, model binaries, virtual environments and plots are ignored by Git. Back up real raw data and metadata separately; keep preprocessing code and the exact model environment with each thesis experiment.

## References used for the implementation

- [Espressif CSI format and configuration](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32/api-guides/wifi.html#wi-fi-channel-state-information): byte order, invalid first word, LLTF subcarrier layout.
- [SciPy Butterworth design](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.butter.html) and [SOS filtering](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.sosfilt.html): filter implementation APIs. The particular cutoff/order here are experiment defaults.
- [scikit-learn GroupShuffleSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupShuffleSplit.html) and [RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html): grouped evaluation and baseline classifier.
- [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html): timeouts and serial reads.
