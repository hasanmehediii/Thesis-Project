# Findings from your ten trials, 2 November 2026

The selected dataset has **47,304 CSI records**: five seated trials and five
without-person controls at 0.825 m. All selected input files and convenient CSV
copies passed integrity checks. Raw files remain unchanged.

## Read the executed notebooks

- [03: raw analysis](../notebooks/03_ten_trials_raw_analysis.ipynb) has the data audit,
  signal comparisons, heatmaps, timing and receiver-boot analysis.
- [04: preprocessing](../notebooks/04_ten_trials_preprocessing.ipynb) shows each DSP
  stage, spectra, autocorrelation, gap sensitivity and exported windows.

The notebooks include saved figures/tables. Regenerate them from the Pulse-Fi root:

```powershell
.\.venv\Scripts\python.exe notebooks\build_trial_notebooks.py
```

## What the raw data shows

Each record has 128 signed bytes, giving 64 complex byte-pair slots. Masking the
first two metadata-invalid slots and observed constant/null positions leaves
**53 common provisional amplitude features**. These are not 53 independently
verified physiological subcarriers. Forty-six rows with another PHY profile are
retained in raw files but excluded from the numerical HT20 comparisons.

Seated and empty-link recordings differ in RSSI and relative amplitude variation:

| Condition | Mean of trial RSSI (dBm) | Mean trial median slot SD/mean |
|---|---:|---:|
| Seated | -63.15 | 0.139 |
| Without person | -56.67 | 0.252 |

In this dataset, the empty-link condition is generally more variable; an empty
link is not a flat or zero signal. The notebooks report trial-level summaries
rather than treating packets as independent participants.

Most original empty-link trials and most repeated seated trials belong to
different receiver boots. Boot, collection time, automatic CSI scaling, and
possibly unrecorded position/movement changes complicate causal interpretation.
This experiment does not validate a general occupancy classifier.

## What preprocessing found

The pipeline uses the [Pulse-Fi paper's](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf)
DC removal, Butterworth prototype order 3 with 0.8–2.17 Hz band, and
Savitzky–Golay window 15/order 3. Documented offline choices add per-segment 80 Hz
linear interpolation, a 50 ms gap split, forward/backward filtering, five-second
edge exclusions, and target-blind median normalized spectra across slots.

The primary 10-second Welch spectra have 6 BPM bin spacing and 9 BPM Hann
equivalent noise bandwidth. Candidate values below are frequencies multiplied by
60; they are **not validated heart-rate predictions**.

| Seated trial | Your manual reference (BPM) | Primary spectral candidate (BPM-equivalent) |
|---|---:|---:|
| 1 | 83 | 60 |
| 2 | 92 | 66 |
| 3 | 95 | 108 |
| 4 | 96 | 66 |
| 5 | 93 | 90 |

The mean absolute candidate/reference difference is 19 BPM. It is a descriptive
comparison with unsynchronized readings, not validated HR MAE. The candidate was
chosen without consulting the reference. Selecting a different slot or filter
setting because it happens to match the BPM would bias this result.

Empty-link candidates also occur at **54–108 BPM-equivalent**. This is direct
evidence that a bandpass/peak detector alone cannot identify heartbeat here.
Changing the diagnostic interpolation-gap limit from 50 to 100 ms changes S4's
candidate from 66 to 96 and S5's from 90 to 60. The primary rule remains 50 ms;
alternatives are reported for sensitivity, not selected to improve agreement.

## Useful derived outputs

The pipeline saves per-segment amplitude, DC-removed, bandpass and smoothed arrays;
source-row interpolation support; edge-valid masks; spectra; normalized windows;
and configuration/input/source checksums. The current run is located through
`artifacts/reports/ten_trials_20261102/latest_processing.json`.

At a five-second stride, the primary rule yields **44 ten-second, 19 twenty-second,
and 8 thirty-second windows**. All eight 30-second windows are controls: **no seated
30-second window** survives the strict gap/edge policy. Larger interpolation
limits could create longer sequences but would assume information through larger
unobserved gaps. Missing samples are not recovered measurements.

Windows retain session/segment IDs and their original time intervals. They are
standardized per window/slot. `manual_trial_reference_bpm` is context;
`label_synchronized` is false. Empty-link references remain missing, never zero.
The arrays are exploratory inputs, not an independently labeled training dataset.

## Implications for the implementation

Acquisition and the offline processing path work on your own data. Reliable
heartbeat recovery has not yet been demonstrated. The next useful improvements
are continuous CSI, synchronized reference readings with the meter model and
update timing recorded, and balanced seated/control recordings within each boot.
Keep geometry and antenna orientation fixed and annotate movement/cuff events.

Before training the LSTM, collect enough independent, aligned sessions and verify
the feature-slot mapping. Split by session/subject before filtering/windowing;
randomly splitting overlapping windows would share signal context between sets.
Use no-person data for negative controls or presence/quality gating, rather than
assigning zero BPM as an HR regression target.
