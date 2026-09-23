# WiFi CSI Presence Detection — Empty Room vs. Person in Room

**Data:** `empty_room.csv` (290 frames, ~61.3 s) and `one_person_in_room.csv` (301 frames, ~61.8 s), single AP (`FC:E8:C0:7B:F2:1C`), 256-length CSI / 126 valid amplitude subcarriers per frame. In the person capture, the subject walked, sat, and raised a hand during the window.

---

## 1. Summary of Findings

| Metric | Empty room | Person in room | Change |
|---|---|---|---|
| RSSI mean | −56.47 dBm | −59.95 dBm | ↓ 3.5 dB weaker |
| RSSI std dev | 0.77 dBm | 2.28 dBm | **~3x more variable** |
| Mean amplitude | 32.59 ± 3.62 | 30.90 ± 2.83 | ↓ slightly lower |
| Per-subcarrier variance (mean) | 19.29 | 12.53 | ↓ lower (see §4 — confounded) |
| Per-subcarrier variance (median) | 11.21 | 6.55 | ↓ lower (see §4 — confounded) |
| Sharp composite-amplitude "dip" events | 14 | 3 | Fewer in person capture |

**Bottom line:** RSSI is the cleanest, most trustworthy presence signal in this pair of recordings. The amplitude-variance features are real but currently confounded by a recurring artifact in the empty-room capture (see §4) and should not yet be trusted as a movement indicator on their own.

---

## 2. RSSI: the clearest signal

RSSI dropped by about 3.5 dB on average and became roughly three times more variable when a person was present — consistent with a human body attenuating and scattering the direct and multipath signal components as they move through the space.

![RSSI over time](images/chart_rssi_timeseries.png)

![RSSI mean and std comparison](images/chart_rssi_bars.png)

The empty-room RSSI trace is nearly flat (std 0.77 dB) — a static room with only furniture gives a very stable channel. The person trace visibly swings by several dB throughout the minute, tracking the subject's movement.

---

## 3. Subcarrier amplitude time series

Plotting four representative subcarriers (indices 20, 63, 80, 105) side by side shows both recordings share a fast, jagged frame-to-frame "jitter" of similar scale — this baseline noise is present with or without a person, and is most likely ESP32 CSI-extraction / quantization jitter rather than anything environmental.

![Subcarrier amplitude time series](images/chart_subcarrier_timeseries.png)

What differs is the presence of **sharp, synchronized dips** across subcarriers — visible as sudden drops that line up at the same timestamp across all four subcarriers. These stand out more, and occur more often, in the empty-room recording.

---

## 4. Per-subcarrier variance — a confounded result

Averaging temporal variance across all 126 subcarriers gives a *lower* variance for the person capture (12.53) than the empty capture (19.29) — the opposite of the usual "movement increases CSI variance" expectation. Plotting variance per subcarrier index confirms this holds broadly, not just in a couple of outlier subcarriers:

![Per-subcarrier variance profile](images/chart_subcarrier_variance.png)

This is explained by §5 below, not by the person's presence damping the channel.

---

## 5. Root cause: periodic dip artifact in the empty-room capture

Computing a composite signal (mean amplitude across all subcarriers per frame) and flagging frames that drop sharply below the local rolling mean (z < −2, 15-frame window) finds:

- **14 dip events** in the empty-room capture (≈ every 4–5 s)
- **3 dip events** in the person capture

![Composite amplitude with detected dips](images/chart_composite_dips.png)

These dips are large, hit every subcarrier at once, and recur at a fairly regular cadence in the empty-room file — the signature of a periodic hardware or environmental event (e.g. AGC recalibration, a scheduled retransmission, or interference from another device) rather than room occupancy. Because variance is sensitive to a small number of large deviations, these 14 dips are what's inflating the empty-room variance figures in §4 — **not** the absence of a person. The 3 dips in the person capture may include genuine movement-induced disruptions, but amplitude alone can't distinguish them from the same artifact happening less often.

---

## 6. Implications for the WiFi CSI thesis pipeline

1. **RSSI standard deviation is currently the most reliable presence feature** in this data pair — cleanly separated (0.77 vs. 2.28 dBm) with no ambiguity.
2. **Amplitude variance is not yet safe to use as a raw feature** — it needs the periodic-dip artifact removed or explained first, or it will mislead a classifier during training.
3. Suggested next steps:
   - Inspect the ESP32 firmware/capture loop for anything cyclic on a ~4–5 s period (logging writes, calibration routines, watchdog resets).
   - Re-run a longer empty-room baseline to confirm whether the dip period is stable — if so, it can be notch-filtered or excluded before computing variance-based features.
   - If your CSI extraction also captures phase, evaluate phase-based features, which are typically more sensitive to human motion and less affected by this kind of amplitude artifact.
   - Consider a robust dispersion measure (e.g. median absolute deviation) instead of variance, which is less sensitive to a small number of large dips.

---

*Generated from `empty_room.csv` and `one_person_in_room.csv`. Charts computed directly from the uploaded amplitude and RSSI data.*
