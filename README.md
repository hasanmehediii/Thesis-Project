# Wi-Fi CSI + AI Literature Review Matrix

**Purpose:** Final-year thesis planning on contactless human sensing using Wi-Fi Channel State Information (CSI) and AI/ML.

> **Note:** The email contained duplicate links for the 2024 Scientific Reports presence-detection paper. The Hackster and UC Santa Cruz pages are useful supporting/implementation sources, but they are not research papers, so they are listed separately. The **Gap / Thesis Opportunity** column is a research synthesis for thesis planning, not necessarily a direct claim by the paper authors.

## Core Research Papers

| # | Paper | Research Problem | CSI / Signal Processing | AI / ML Model | Hardware / Dataset | Main Reported Result | Limitations / Gap / Thesis Opportunity |
|---|---|---|---|---|---|---|---|
| 1 | **Pulse-Fi: A Low-Cost System for Accurate Heart Rate Monitoring Using Wi-Fi Channel State Information** - Kocheta, Bhatia & Obraczka, 2025, IEEE DCOSS-IoT | Contactless heart-rate estimation using low-cost commodity Wi-Fi | Uses **CSI amplitude only**. Pipeline: amplitude conversion -> stationary-noise removal -> Butterworth band-pass filtering (0.8-2.17 Hz) -> Savitzky-Golay smoothing -> segmentation and normalization | Compact **LSTM** for continuous BPM regression | Two datasets: **ESP-HR-CSI** (2 ESP32 boards, 7 participants, 1/2/3 m) and **EHealth** (Raspberry Pi 4B/Nexmon, 118 participants, 17 positions/activities) | Best reported 30 s-window MAE: **0.46 BPM** on ESP-HR-CSI and **0.14 BPM** on EHealth; designed to fit roughly **500-600 KB** | ESP32 dataset is small; accuracy improves with longer windows; paper focuses on heart rate rather than multi-person/general-purpose sensing. **Opportunity:** reproduce on ESP32, test shorter windows, motion robustness, respiration, cross-room and multi-person settings. |
| 2 | **Human Biometric Signals Monitoring based on WiFi Channel State Information using Deep Learning** - Liu et al., 2022, arXiv | Simultaneous heart-rate + respiration estimation and four-stage sleep classification | Uses **CSI amplitude and phase** from 56 subcarriers; studies sampling rate/duration and LOS vs NLOS | **H3RN CNN** with one input/two outputs for heart + respiration; **W2SN** and CPC-based CNNs for sleep stage classification | Two modified **TP-Link TL-WDR4300** 802.11n routers, 2.4 GHz, 20 MHz; ECG device for HR/respiration ground truth and Fitbit Inspire HR for sleep labels | HR MAE **0.6042 BPM**, respiration MAE **0.2 BPM**; reported accuracies **98.581% HR**, **99.109% respiration**; sleep-stage accuracy **95.925%** | NLOS performance drops (reported HR accuracy **92.9%** through a wall). **Opportunity:** improve NLOS/environment generalization, migrate to cheaper ESP32 hardware, compare amplitude-only vs amplitude+phase models. |
| 3 | **Elderly and visually impaired indoor activity monitoring based on Wi-Fi and Deep Hybrid convolutional neural network** - Deepa et al., 2023, Scientific Reports | Human activity recognition for elderly / visually impaired monitoring | CSI ratio to reduce noise and phase offset; dimensionality reduction with **t-SNE**; micro-Doppler **spectrogram** generation | **DHCNN** combining CNN + LSTM + self-attention + dense classifier | CSI collected with a regular Wi-Fi NIC; experiments discuss activities such as walking, tripping and sitting; additional HAR data are also evaluated | Reported overall activity-recognition accuracy of about **99%** | The paper itself motivates the problem by noting sensitivity of Wi-Fi HAR to environmental variation. **Opportunity:** rigorous cross-room / rearranged-furniture evaluation, lightweight models, ESP32 implementation, fall-detection-focused dataset. |
| 4 | **WiFi-based non-contact human presence detection technology** - Zhang et al., 2024, Scientific Reports | Binary/non-contact human presence detection | **Low-pass / Butterworth filtering + wavelet transform** for denoising; CSI amplitude/phase represent channel changes | **Self-organizing neural network** for feature extraction + **Softmax** classifier | 1 transmitting + 3 receiving antennas, **Intel 5300** NICs, 30 subcarriers; laboratory and conference-room environments; data cover occupied/unoccupied states | Overall **TPR about 99.5%**, **FPR about 1.2%**; conference/lab average TPR about **98.8% / 98.4%** | Furniture rearrangement reduced TPR by about **1.8% (lab)** and **2.1% (conference room)**. Authors also state that the system does not identify specific movements or simultaneous multi-person actions. **Opportunity:** cross-environment robustness, activity recognition, multi-person sensing, low-cost hardware. |
| 5 | **WhoFi: Deep Person Re-Identification via Wi-Fi Channel Signal Encoding** - Avola et al., 2025, arXiv | Person re-identification from Wi-Fi CSI rather than cameras | Uses CSI **amplitude sequences**; studies filtering, sequence length and data augmentation | Modular DNN with **Transformer encoder**; compares LSTM, Bi-LSTM and Transformer; uses **in-batch negative loss** | Public **NTU-Fi** HID dataset: 14 subjects, 60 samples/person, two TP-Link N750 routers, 3 x 114 x 2000 CSI amplitude samples | Transformer: **Rank-1 95.5%**, **Rank-3 98.1%**, **Rank-5 99.1%**, **mAP 88.4%** | Dataset has only 14 identities and the paper explicitly highlights the need for scalable methods that generalize across individuals and sensing environments. **Opportunity:** larger subject pool, cross-room/domain adaptation, privacy-preserving radio biometrics. |

## Supplementary Sources from the Email

| Source | Type | Why it is useful for your thesis |
|---|---|---|
| **Measuring Heart Rate Using Wi-Fi** - Nick Bild, Hackster.io (2025) | Implementation / tutorial, **not a research paper** | Reproduces a Pulse-Fi-like setup with two ESP32 boards, a MAX30102 sensor for ground truth, Python processing and a TensorFlow LSTM. Very useful if you want to build an early prototype. |
| **WiFi signals can measure heart rate - no wearables needed** - UC Santa Cruz News (2025) | University news article, **not a research paper** | Accessible summary of Pulse-Fi; explains the 118-participant study, positions, distance robustness and low-cost ESP32/Raspberry Pi motivation. |
| IEEE Xplore link `arnumber=11096342` | Publisher link | This is the **Pulse-Fi** paper already included as Paper 1, so it should not be counted as a separate literature item. |
| Repeated Scientific Reports link `s41598-024-54077-x` | Duplicate link | Same **WiFi-based non-contact human presence detection technology** paper already included as Paper 4. |

## Thesis-Oriented Comparison

| Direction | Best starting paper(s) | Relative difficulty | A realistic thesis extension |
|---|---|---|---|
| **Human presence detection** | Zhang et al. (2024) | Low-Medium | Reproduce presence/no-presence on ESP32 and evaluate unseen rooms, people, distances and furniture layouts. |
| **Activity / fall recognition** | Deepa et al. (2023) + Zhang et al. (2024) | Medium | Presence -> walking/sitting/standing/fall classification with a lightweight CNN-LSTM/Transformer; test cross-room generalization. |
| **Heart-rate / respiration sensing** | Pulse-Fi (2025) + Liu et al. (2022) | Medium-High | ESP32 CSI + pulse-oximeter ground truth; compare LSTM/CNN/Transformer and reduce the observation window while keeping low MAE. |
| **Person identification / Re-ID** | WhoFi (2025) | High | Evaluate generalization to unseen clothing, rooms and larger subject groups; explore compact Transformer embeddings. |

## Recommended Reading Order

1. **Zhang et al. (2024)** - easiest entry point to CSI-based presence sensing and the paper you already started.
2. **Pulse-Fi (2025)** - practical low-cost ESP32 direction and a strong example of an end-to-end system.
3. **Deepa et al. (2023)** - activity-recognition pipeline and environment-robustness motivation.
4. **Liu et al. (2022)** - deeper physiological-signal processing and CNN-based multi-task learning.
5. **WhoFi (2025)** - advanced Transformer / metric-learning direction for person re-identification.

## Source Links

- Pulse-Fi paper (open PDF): https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf
- IEEE Pulse-Fi DOI: https://doi.org/10.1109/DCOSS-IoT65416.2025.00037
- Hackster implementation: https://www.hackster.io/nickbild/measuring-heart-rate-using-wi-fi-e61743
- UC Santa Cruz Pulse-Fi summary: https://news.ucsc.edu/2025/09/pulse-fi-wifi-heart-rate/
- Elderly / visually impaired Wi-Sense paper: https://www.nature.com/articles/s41598-023-48860-5
- Biometric signals + sleep paper: https://arxiv.org/pdf/2203.03980
- Human presence paper: https://www.nature.com/articles/s41598-024-54077-x
- WhoFi paper: https://arxiv.org/pdf/2507.12869
