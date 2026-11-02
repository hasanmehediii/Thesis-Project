# Pulse-Fi: নিজস্ব ESP32 CSI গবেষণা

**Firmware update — 3 November 2026:** TX/RX 0.4.0 uses legacy OFDM with 11b rates
disabled, bounded CSI recovery with per-record acquisition epochs, measurement-aware
health checks, and robust serial framing. Both projects build; hardware upload/
validation is pending. Follow the [paired upgrade and bench guide](docs/FIRMWARE_0_4_0.md).

**Latest analysis — 2 November 2026:** Your ten selected 82.5 cm trials have been
audited and processed in [raw analysis](notebooks/03_ten_trials_raw_analysis.ipynb)
and [a separate preprocessing notebook](notebooks/04_ten_trials_preprocessing.ipynb).
Both contain executed outputs. There are 47,304 CSI records and 53 common
provisional amplitude features. Channel differences are visible, but spectral
peaks do not consistently match the five manual BPM references; reliable HR
recovery is not yet demonstrated. See [findings](docs/TEN_TRIAL_FINDINGS_20261102.md)
and [regeneration instructions](notebooks/README.md).

দুইটি **ESP32-WROOM-32** দিয়ে CSI সংগ্রহ, signal processing এবং পরে heart-rate estimation তৈরির প্রকল্প। Application code আমরা নিজেরা লিখব; কোনো repository, tutorial বা Pulse-Fi reproduction-এর source code কপি করব না। ESP-IDF ও সাধারণ Python library dependency হিসেবে ব্যবহার করব।

**বর্তমান অবস্থা (২৯ অক্টোবর ২০২৬):** Original TX/RX firmware, collector, raw plotting এবং offline preprocessing চালু। সর্বশেষ seated 60 s session `20261028T152555Z_7fe9ef90`-এ 4,785 CSI records, 79.78 Hz observed rate, malformed record 0 এবং queue-drop delta 0। আপনার ছয়টি manual pulse reading-এর mean 89 BPM; exact reading times নেই, তাই synchronized training label তৈরি হয়নি। [Raw exploration](notebooks/01_raw_csi_exploration.ipynb) ও [preprocessing notebook](notebooks/02_csi_preprocessing.ipynb)-এ plots ও findings আছে। Preprocessing-এর numerical checks পাস করেছে; PSD/ACF এখনো exploratory diagnostics। HR model training ও accuracy validation বাকি। আগের uncontrolled bench এবং zero-CSI failed attempt আলাদা রাখা আছে।

**এখন শুরু করুন: [দুই ESP32 দিয়ে experiment চালানোর নির্দেশনা](docs/RUN_EXPERIMENT_BN.md)।**

পড়ার ক্রম:

1. [বাংলায় architecture ও algorithm](docs/ARCHITECTURE_BN.md)
2. [Paper থেকে যাচাই করা specification ও অনিশ্চয়তা](docs/PAPER_FACTS.md)
3. [ধাপে ধাপে implementation plan](docs/IMPLEMENTATION_PLAN_BN.md)
4. [Raw data, timestamps ও session format](docs/DATA_CONTRACT.md)
5. [নিজস্ব code বনাম SDK: research implementation policy](docs/ORIGINAL_CODE_POLICY_BN.md)
6. [Windows থেকে code build ও ESP32-তে upload](esp32/UPLOAD_GUIDE_BN.md)
7. [Raw CSI notebook খোলা ও চালানো](notebooks/README.md)

```text
ESP32 TX -- Wi-Fi packet --> মানুষ/ঘর --> ESP32 RX
                                           |
                                      CSI + USB serial
                                           |
                                      Laptop collector
                                           |
                           raw CSV + metadata + quality plots
                                           |
                       amplitude -> cleanup -> filters -> windows
                                           |
                     synchronized reference BPM থাকলে training
                                           |
                              LSTM -> estimated BPM + quality
```

```text
Pulse-Fi/
  esp32/              নিজস্ব transmitter, receiver ও shared protocol
    board_check/      প্রথম boot/serial verification firmware; build যাচাই হয়েছে
    transmitter/
    receiver/
    common/
  collection/         serial capture, session metadata, packet audit
  plotting/           raw/processed signal, timing, heatmap, PSD
  notebooks/          raw exploration ও বাংলা findings
  preprocessing/      byte decoding, validity mask, filters, windows
  training/           dataset, LSTM, training ও checkpoints
  inference/          saved recording এবং পরে live stream prediction
  evaluation/         split audit, baseline, regression metrics
  configs/            প্রস্তাবিত settings ও session template
  docs/               architecture, evidence, algorithm, roadmap
  data/
    raw/              অপরিবর্তিত capture এবং session metadata
    processed/        cleanup output এবং processing provenance
    windows/          X, y, group IDs ও window timestamps
  artifacts/
    models/           model, preprocessing configuration ও split manifest
    figures/          plots
    reports/          quality ও evaluation reports
```

`configs/*.json` এখন configuration/metadata reference; current collector CLI flags নেয়, JSON config সরাসরি load করে না। প্রথমে [60 s bench capture](docs/RUN_EXPERIMENT_BN.md), পরে measured experimental sessions। Filtering, label alignment ও model training পরবর্তী ধাপ।

আমাদের মূল reference: [IEEE DCOSS-IoT 2025 paper](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf)। [October 2025 extension](https://arxiv.org/abs/2510.24744) আলাদা version; দুইটির result এক করে ব্যবহার করব না।
