# Paper evidence and reproduction boundary

Reviewed: 2026-10-24. Primary sources only; no external application source code was read or imported for this scaffold.

## Sources

- **S1:** Kocheta, Bhatia, Obraczka, *Pulse-Fi: A Low-Cost System for Accurate Heart Rate Monitoring Using Wi-Fi Channel State Information*. DCOSS-IoT, June 9-11, 2025; Xplore added August 5. DOI [10.1109/DCOSS-IoT65416.2025.00037](https://doi.org/10.1109/DCOSS-IoT65416.2025.00037). [Author-hosted paper](https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf); [unchanged local reference copy](references/pulse-fi-2025-short.pdf).
- **S2:** Same authors, *PulseFi: A Low Cost Robust Machine Learning System for Accurate Cardiopulmonary and Apnea Monitoring Using Channel State Information*. [arXiv:2510.24744v1, October 15, 2025](https://arxiv.org/html/2510.24744v1). Extended scope; not identical results.
- **S3:** [Espressif ESP-IDF v5.5 Wi-Fi driver / CSI specification](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information).
- **S4:** [Espressif ESP32-WROOM-32 datasheet](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32_datasheet_en.pdf).
- **S5:** [ESP-IDF CSI callback API](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32/api-reference/network/esp_wifi.html): callback-owned memory lifetime.

## Compact extraction

| Item | Verified specification | Evidence |
|---|---|---|
| ESP experiment | Two single-antenna ESP32s; amplitude only; 80 Hz, 20 MHz, 64 reported subcarriers | S1 VI-A |
| Subjects | Seven; seated between devices; 1/2/3 m; five minutes per distance; finger pulse oximeter | S1 VI-A |
| Processing | DC removal; Butterworth N=3, 0.8-2.17 Hz; Savitzky-Golay 15 samples/order 3; overlapping windows | S1 IV |
| Model | LSTM 64, dropout .2, LSTM 32, dropout .2, Dense 16, ReLU, scalar HR output | S1 Fig. 3, visually checked |
| Training | Adam .001; MSE; early-stop patience 10; LR halving; shuffled 64/16/20 split | S1 V |
| Original results | 30 s: ESP MAE .46 BPM; EHealth .14 BPM | S1 Table I |
| Normalization | Per-window, per-subcarrier standardization | S2 IV-5 |
| Scheduler detail | LR halving after five validation epochs without improvement | S2 V-2 |
| Extended tasks | Respiration 0.1-.5 Hz; apnea sigmoid/BCE; shared architectural pattern | S2 III/VI |

The extended paper's prose calls the recurrent blocks “64 LSTM Layers” and “32 LSTM Layers”; its figure specifies LSTM 64/32. We interpret these as **two layers with 64 and 32 hidden units**, not 96 stacked layers. Shared architecture does not establish that all tasks were jointly trained with shared weights.

## যা paper থেকে নির্দিষ্টভাবে পুনর্নির্মাণ করা যায় না

নিচের বিষয়গুলিতে implementation choice নিতে হবে এবং experiment manifest-এ সেই সিদ্ধান্ত লিখতে হবে:

- ESP32-এর exact module/revision, ESP-IDF version, transport protocol, Wi-Fi channel, packet payload, PHY rate ও firmware configuration। WROOM-32 ব্যবহার আমাদের hardware choice; paper-এর exact board বলে দাবি করা যাবে না।
- কোন LTF/bin ব্যবহার করা হয়েছে, invalid/null/pilot bin-এর mask, mixed packet layout-এর handling এবং হারানো packet-এর নিয়ম। “64” দেখেই 64টি পরিষ্কার physiological channel ধরে নেওয়া যাবে না।
- DC removal-এর exact implementation এবং causal বনাম forward/backward Butterworth application।
- Short paper-এ normalization-এর সম্পূর্ণ নিয়ম; extended version এখানে বেশি পরিষ্কার।
- Ground-truth timestamp alignment, oximeter delay, label aggregation, device update interval ও missing label policy।
- Batch size, epoch cap, random seed, exact LSTM backend/default gate settings, sequence-return settings এবং exact trained weights।
- Shuffling কোন grouping-এর মধ্যে হয়েছে এবং overlapping windows train/test boundary অতিক্রম করেছিল কি না। প্রকাশিত বর্ণনা থেকে leakage ঘটেছে বলে নিশ্চিত হওয়া যায় না; একইভাবে subject-independent generalization-ও ধরে নেওয়া যায় না।

S1-এর Table I-তে “MAPE” নামে প্রায় 99-এর values আছে; এগুলোকে standard percentage error বলে ব্যবহার করব না। S2 Eq. 6 অনুসারে conventional MAPE আলাদাভাবে গণনা করব। Published values benchmark context; আমাদের hardware-এ একই error পাওয়ার প্রতিশ্রুতি নয়।

## আমাদের সিদ্ধান্ত, paper-এর দাবি নয়

Transport হবে প্রথমে SoftAP TX -> associated STA RX, timed UDP probes। Target 80 probes/s; actual CSI callback rate আলাদাভাবে মাপব। Laptop-এ processing/training হবে। Split করব subject/session ধরে **window বানানোর আগে**। Reference sensor না থাকা capture-এর label হবে null।

Framework হিসেবে ESP-IDF ও scientific library ব্যবহার করা হবে; নিজেদের application logic, data parser ও orchestration নিজেরা লিখব। SDK/driver বা LSTM framework সম্পূর্ণ নতুন করে লেখার দাবি করব না। Existing `esp-csi/` বা অন্য experiment-এর source code এই project-এ কপি করা হবে না।
