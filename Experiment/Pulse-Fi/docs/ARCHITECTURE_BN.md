# Architecture এবং আমাদের algorithm

Paper-এর নির্দিষ্ট numerical specification [evidence table](PAPER_FACTS.md)-এ এক জায়গায় রাখা আছে। নিচের ব্যাখ্যা ও algorithm আমাদের implementation design; যেখানে paper বিস্তারিত দেয়নি সেখানে সিদ্ধান্তও স্পষ্ট করা হয়েছে।

## ১. আমরা আসলে কী মাপব?

একটি Wi-Fi packet-এর payload-এ মানুষের heart rate লেখা থাকে না। Receiver পরিচিত training signal থেকে wireless channel-এর response অনুমান করে। বিভিন্ন subcarrier-এর সেই complex response-ই CSI। মানুষের শরীর, বুকের নড়াচড়া, দেয়াল ও আসবাব signal-এর বিভিন্ন পথ বদলায়; তাই একই packet বারবার পাঠালেও measured channel বদলাতে পারে।

একটি subcarrier-এর জন্য লিখতে পারি:

```text
H[t,k] = R[t,k] + j I[t,k]
A[t,k] = sqrt(R[t,k]^2 + I[t,k]^2)
```

এখানে `t` হলো সময়, `k` subcarrier, `R/I` complex coefficient-এর দুই অংশ। `A` হলো amplitude। একটি session থেকে তাই একটিমাত্র signal নয়, সময়ের সঙ্গে বদলানো একাধিক amplitude trace পাওয়া যায়। RSSI আলাদা metadata; সেটি CSI matrix-এর বিকল্প নয়।

বুকের সামান্য নড়াচড়া থেকে heartbeat-সংশ্লিষ্ট পরিবর্তন বের করাই গবেষণার কঠিন অংশ। শ্বাস, শরীর ঘোরানো, antenna নড়ানো বা packet timing-এর সমস্যা একই data-তে থাকতে পারে। পরিষ্কার দেখানো periodic graph পাওয়া মানেই heartbeat প্রমাণিত হয়নি।

## ২. Hardware থেকে laptop পর্যন্ত

```mermaid
flowchart LR
    TX[ESP32 TX: Wi-Fi probes] --> ROOM[মানুষ এবং wireless channel]
    ROOM --> RX[ESP32 RX: CSI callback]
    RX --> QUEUE[Bounded queue]
    QUEUE --> UART[Serial writer task]
    UART --> LOG[Laptop: raw CSV এবং session metadata]
    LOG --> QA[Timing audit এবং raw plots]
    QA --> DSP[Decode, mask, resample, filter]
    DSP --> WIN[Window এবং normalization]
    WIN --> MODEL[LSTM regression]
    MODEL --> OUT[BPM estimate এবং quality status]
    GT[Reference sensor, পরে যুক্ত হবে] --> LABEL[Timestamp alignment এবং labels]
    LABEL --> TRAIN[Training]
    WIN --> TRAIN
    TRAIN --> MODEL
```

আমাদের প্রথম transport choice: TX নিজের SoftAP চালাবে; RX সেই network-এর station হবে। TX নির্দিষ্ট সময়ে UDP packet পাঠাবে। Internet বা তৃতীয় router লাগবে না। এটি আমাদের নির্বাচিত design; paper একই network configuration ব্যবহার করেছে—এমন প্রমাণ পাওয়া যায়নি।

RX-এ CSI callback buffer ও প্রয়োজনীয় metadata নিজের queue-তে copy করবে। Callback-এর ভিতরে CSV formatting, filter, serial write বা model inference হবে না। Buffer callback শেষে আর ব্যবহারযোগ্য নয়; কাজেই শুধু pointer রেখে দেওয়া যাবে না। Queue full হলে counter বাড়বে; silent drop হবে না। এই lifecycle-এর ভিত্তি [Espressif API](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32/api-reference/network/esp_wifi.html)।

Laptop collector serial stream সংরক্ষণ করবে। CSV হলো table format; plotting আলাদা কাজ। Raw CSV কখনো filtered signal দিয়ে overwrite হবে না। একই capture থেকে পরে processing-এর একাধিক version তৈরি করা যাবে।

## ৩. Preprocessing-এর প্রতিটি ধাপ কেন দরকার

**Decode ও validity check:** ESP32 CSI byte order imaginary, তারপর real। LTF ও PHY configuration অনুযায়ী layout যাচাই করতে হবে। `first_word_invalid` হলে প্রথম চার byte-এর coefficient invalid ধরব। Bin-এর index সরিয়ে অন্য subcarrier দিয়ে জায়গা পূরণ করব না। বিস্তারিত: [Espressif CSI specification](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)।

**Timing:** packet count-কে সরাসরি সময় বলা যাবে না। Hardware timestamp ও receiver monotonic time থেকে gap/jitter মাপব। প্রয়োজন হলে contiguous ভালো segment-কে uniform time grid-এ resample করব। বড় gap, board reboot ও layout change-এর ওপর interpolation চালিয়ে signal বানাব না।

**Amplitude:** প্রতিটি valid complex coefficient থেকে magnitude বের করব। সব subcarrier অন্ধভাবে average করলে কিছু useful variation মুছে যেতে পারে। প্রথম model-এ valid subcarrier-গুলো আলাদা feature থাকবে। PCA বা best-bin selection প্রথম reference pipeline-এর অংশ হিসেবে বসাব না; পরে comparison experiment হতে পারে।

**DC removal:** একটি trace-এর স্থির offset বাদ দিলে ছোট variation দেখা সহজ হয়। আমাদের offline starting choice হবে contiguous segment-এর per-subcarrier mean subtraction। এর অর্থ সব environmental noise চলে গেছে নয়। চলমান disturbance ও respiration harmonic এখনও থাকতে পারে।

**Band-pass:** [paper specification](PAPER_FACTS.md) অনুযায়ী heartbeat frequency band দিয়ে signal pass করব। `BPM = 60 × frequency_Hz`; যেমন 1.2 Hz মানে 72 BPM। Filter-এর range-এর বাইরে heart rate থাকলে সেই component suppress হতে পারে; এই range-এর বাইরে estimate যাচাই করা হয়েছে ধরে নেব না। Filter timestamp সমস্যা বা বড় body motion ঠিক করতে পারে না।

**Smoothing:** band-pass-এর পরে Savitzky-Golay local polynomial smoothing থাকবে। Window length sample-এ দেওয়া; sample rate বদলালে এর সময়ের দৈর্ঘ্যও বদলে যায়। তাই preprocessing artifact-এর সঙ্গে actual rate ও filter parameters রাখতে হবে।

**Window:** uniform signal-এর একটি সময়খণ্ডকে model-এর sample বানাব।

```text
T = round(window_seconds × sampling_rate_hz)
X_window.shape = (T, K)
X_batch.shape  = (batch_size, T, K)
```

`K` হবে documented validity mask-এর পরে retained feature count। Input dimension আগেই hard-code করা যাবে না। Window session, reboot, বড় gap বা split boundary পার হবে না।

**Normalization:** আমাদের reference design-এ window-এর প্রতিটি subcarrier আলাদাভাবে standardize হবে:

```text
Z[:,k] = (X[:,k] - mean(X[:,k])) / max(std(X[:,k]), epsilon)
```

Constant/invalid channel আলাদা quality rule-এ বাদ যাবে; epsilon দিয়ে খারাপ channel-কে ভালো ঘোষণা করব না। Per-window statistics নিজের window থেকেই নেওয়া হয়; কোনো global learned feature selector/scaler যোগ করলে শুধু training groups-এ fit করতে হবে।

## ৪. Model কী শিখবে?

Paper-এর model specification [evidence table](PAPER_FACTS.md)-এ আছে। আমাদের implementation-এ প্রথম recurrent layer পুরো sequence পরের recurrent layer-কে দেবে; দ্বিতীয় layer-এর শেষ representation dense head-এ যাবে। এটি standard many-to-one implementation choice; exact original code পাওয়া গেছে বলে দাবি নয়।

```text
(B,T,K)
   -> LSTM(hidden=64, return_sequences=True) -> (B,T,64)
   -> Dropout(0.2)
   -> LSTM(hidden=32, return_sequences=False) -> (B,32)
   -> Dropout(0.2)
   -> Dense(16) -> ReLU
   -> Dense(1, linear) -> (B,1): estimated BPM
```

এখানে classification label যেমন empty/person লাগবে না; supervised target হবে একটি continuous BPM value। Dropout শুধু training-এ সক্রিয় থাকবে। LSTM-এর gate activation-কে Dense head-এর ReLU-এর সঙ্গে গুলিয়ে বদলাব না। Dense feature দেখে heartbeat waveform বা beat-by-beat timing output পাওয়া গেছে বলা যাবে না।

Training-এর আগে CSI window-এর সময়ের সঙ্গে reference sensor-এর valid readings মিলিয়ে label বানাতে হবে। আমাদের initial label choice: window-এর পর্যাপ্ত অংশে থাকা reference readings-এর median। Clock offset, sensor delay, coverage ও aggregation rule manifest-এ থাকবে। Label না থাকলে sample দিয়ে supervised HR training হবে না।

এখন reference sensor নেই। তাই আমাদের session-এর `reference_available=false`, `label_status=unlabeled` হবে। Filtered signal থেকে FFT peak পাওয়া গেলে সেটি exploratory candidate; সেই একই peak-কে training label বানিয়ে পরে তার বিরুদ্ধেই model accuracy মাপব না।

## ৫. সম্পূর্ণ proposed algorithm

```text
ACQUIRE
  load collection settings; create a unique session and boot ID
  TX starts its AP; RX associates; verify the expected peer MAC
  TX schedules Wi-Fi probes on monotonic deadlines
  on each RX CSI callback:
    validate source and bounds
    assign callback sequence and capture receiver timestamp
    copy bytes + metadata into bounded queue, or increment drop counter
  writer task emits versioned records and periodic counters
  laptop saves raw records, host timestamps, session JSON and malformed lines
  audit rate, gaps, layout, saturation and drop counters
  plot raw amplitude, RSSI, interarrival times, heatmap and spectrum

BUILD DATASET, WHEN LABELS EXIST
  assign whole subjects/sessions to train/validation/test first
  for each independent session inside its assigned split:
    decode and apply a fixed documented subcarrier mask
    split at reboot/layout change/long gap
    resample only short admissible gaps on a uniform time grid
    remove DC -> band-pass -> smooth, independently inside each segment
    exclude filter edges and invalid regions
    create windows and normalize each window
    align independent reference readings; reject insufficient label coverage
    save X, y, timestamps, subject/session/split IDs and configuration hash

TRAIN AND EVALUATE
  compare constant training-median and spectral baselines
  fit LSTM using only training groups; tune using validation groups
  select checkpoint; evaluate once on untouched test groups
  report BPM errors, coverage and per-session/person/distance breakdown
  replay a saved capture using the saved preprocessing + model artifact
  then implement a separate latency-tested live pipeline
```

আমাদের practical stride প্রথমে এক সেকেন্ড; paper-এর এক-packet shift আলাদা reproduction experiment হবে। এক সেকেন্ড stride-তেও window overlap থাকে, তাই random window split করা চলবে না।

## ৬. কেন প্রথমে laptop?

WROOM-32-তে 520 KB SRAM আছে; Wi-Fi, stack ও queue-ও memory নেয় ([module datasheet](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32_datasheet_en.pdf))। নিজের arithmetic অনুযায়ী 30 সেকেন্ড × 80 samples/s × 64 coefficients × 4 bytes = **614,400 bytes**, প্রায় 600 KiB, শুধু input buffer-এই লাগে। এটি measured model memory নয়।

তাই প্রথম working system-এ ESP32 কেবল acquisition করবে। Training ও inference laptop-এ হবে। পরে streaming processing, ছোট windows/feature count, quantization এবং actual peak RAM/latency মেপে embedded inference নিয়ে সিদ্ধান্ত নেব। Model file ছোট হলেই full pipeline MCU-তে চলবে—এমন সিদ্ধান্ত নেব না।

## ৭. Offline ও live processing-এর পার্থক্য

Offline analysis-এ আমাদের starting choice হবে SOS Butterworth-এর forward/backward application। এটি future sample ব্যবহার করে এবং effective magnitude response পরিবর্তন করে; একমুখী filter-এর সমতুল্য বলে দাবি নয়। Centered smoothing-ও look-ahead নেয়।

Live version-এ causal filter state এবং smoothing delay স্পষ্ট করতে হবে। সেই version-এর data দিয়েই model পুনরায় train/evaluate করতে হবে। Sliding output প্রতি সেকেন্ডে এলেও initial window পূর্ণ হওয়ার অপেক্ষা ও filter delay বাদ যায় না।
