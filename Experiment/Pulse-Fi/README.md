# Pulse-Fi: নিজস্ব ESP32 CSI গবেষণা

দুইটি **ESP32-WROOM-32** দিয়ে CSI সংগ্রহ, signal processing এবং পরে heart-rate estimation তৈরির প্রকল্প। Application code আমরা নিজেরা লিখব; কোনো repository, tutorial বা Pulse-Fi reproduction-এর source code কপি করব না। ESP-IDF ও সাধারণ Python library dependency হিসেবে ব্যবহার করব।

**বর্তমান অবস্থা (২৪ অক্টোবর ২০২৬):** Architecture, algorithm ও roadmap প্রস্তুত। প্রথম নিজস্ব [board-check firmware](esp32/board_check/README.md) ESP-IDF v6.1 দিয়ে সফলভাবে build হয়েছে; board-এ flash/runtime পরীক্ষা বাকি। CSI transmitter/receiver, collector ও trained model এখনো implement হয়নি। Reference BPM sensor এখন নেই, তাই acquisition milestone হবে **unlabeled CSI collection ও quality যাচাই**।

পড়ার ক্রম:

1. [বাংলায় architecture ও algorithm](docs/ARCHITECTURE_BN.md)
2. [Paper থেকে যাচাই করা specification ও অনিশ্চয়তা](docs/PAPER_FACTS.md)
3. [ধাপে ধাপে implementation plan](docs/IMPLEMENTATION_PLAN_BN.md)
4. [Raw data, timestamps ও session format](docs/DATA_CONTRACT.md)
5. [নিজস্ব code বনাম SDK: research implementation policy](docs/ORIGINAL_CODE_POLICY_BN.md)
6. [Windows থেকে code build ও ESP32-তে upload](esp32/UPLOAD_GUIDE_BN.md)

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

`configs/*.json` এখন CSI collection-এর design template; collector এখনো implement হয়নি। এখন প্রথমে [board-check firmware upload](esp32/board_check/README.md), তারপর [ESP32 specification](esp32/README.md) অনুসারে transmitter ও receiver লেখা হবে।

আমাদের মূল reference: [IEEE DCOSS-IoT 2025 paper](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf)। [October 2025 extension](https://arxiv.org/abs/2510.24744) আলাদা version; দুইটির result এক করে ব্যবহার করব না।
