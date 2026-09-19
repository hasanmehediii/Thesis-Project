# ESP32 WiFi CSI দিয়ে Human Presence / Movement Detection — Experiment Guide

> **ESP32-WROOM firmware:** এই repository-তে [transmitter, receiver এবং flash করার নির্দেশনা](esp32/README.md) যোগ করা হয়েছে। এই implementation ESP-IDF v5.4.2, nominal **50 packets/sec** এবং **460800 baud** ব্যবহার করে। নিচের general guide-এর 100 packets/sec ও 115200 baud example-এর পরিবর্তে এই firmware-এর settings অনুসরণ করবে।

## 1. Experiment-এর লক্ষ্য

এই experiment-এর প্রথম লক্ষ্য **perfect accuracy পাওয়া নয়**। লক্ষ্য হলো পুরো end-to-end pipeline নিজে হাতে চালানো:

```text
ESP32 #1 (Transmitter)
        |
        | WiFi packets
        v
     Environment
        |
        | মানুষ থাকলে/হাঁটলে signal বদলাবে
        v
ESP32 #2 (Receiver + CSI)
        |
        | USB Serial
        v
      Laptop
        |
        ├── CSI data save
        ├── CSV dataset
        ├── Signal visualization
        ├── Feature extraction
        ├── ML model training
        └── Empty / Human prediction
```

প্রথম version সফল ধরা হবে যখন:
- ESP32 #1 packet transmit করতে পারবে।
- ESP32 #2 CSI output দিতে পারবে।
- Laptop-এ CSI data save করা যাবে।
- `Empty Room` এবং `Person Walking` data collect করা যাবে।
- CSI graph plot করা যাবে।
- Simple ML model train করা যাবে।
- Model `Empty` বনাম `Walking/Human` কিছুটা distinguish করতে পারবে।

### উদাহরণ
প্রথম model যদি 65–75% accuracy দেয়, তবুও experiment সফল। কারণ প্রথম লক্ষ্য হলো **পুরো pipeline কাজ করানো**।

---

## 2. Original Research Paper-এর সাথে সম্পর্ক

যে paper পড়া হয়েছে সেখানে Intel 5300 NIC, multiple receiving antenna এবং CSI toolbox ব্যবহার করা হয়েছে। আমাদের setup হবে দুইটি ESP32 দিয়ে একটি low-cost proof-of-concept।

```text
Human movement
      ↓
WiFi propagation পরিবর্তন
      ↓
CSI পরিবর্তন
      ↓
Machine Learning
      ↓
Human / Empty classification
```

### উদাহরণ
Paper-এ multi-antenna setup থাকলেও প্রথম demo-তে:

```text
1 ESP32 Transmitter + 1 ESP32 Receiver
```

ব্যবহার করা হবে।

---

## 3. প্রয়োজনীয় Hardware

- 2 × ESP32 board
- 2 × USB cable
- 1 × Laptop
- একটি indoor room
- TX এবং RX রাখার জন্য স্থির জায়গা
- Optional: measuring tape, power bank, stand/tripod

### উদাহরণ

```text
ESP32 TX  <-------- 2 meter -------->  ESP32 RX
                       ↑
                    মানুষ হাঁটবে
```

---

## 4. Laptop কি যথেষ্ট?

তোমার laptop:

```text
CPU: Ryzen 5 Pro 7540U
RAM: 32 GB DDR5 6400 MHz
GPU: Dedicated GPU নেই
```

এই project-এর জন্য যথেষ্ট। নিচের modelগুলো CPU-তেই চালানো যাবে:

- Random Forest
- SVM
- XGBoost
- Small Neural Network
- Small 1D CNN
- Small LSTM

বড় deep learning experiment হলে পরে Google Colab বা Kaggle GPU ব্যবহার করা যাবে।

### উদাহরণ
কয়েক হাজার বা কয়েক দশ হাজার feature sample দিয়ে Random Forest train করতে dedicated GPU দরকার নেই।

---

## 5. Software Stack

Recommended:

```text
ESP-IDF
Espressif ESP-CSI project/examples
Python 3
VS Code
Git
```

Python packages:

```bash
pip install numpy pandas matplotlib scikit-learn pyserial joblib
```

পরে দরকার হলে:

```bash
pip install torch
```

### উদাহরণ
প্রথম Random Forest/SVM baseline-এর জন্য PyTorch দরকার নেই।

---

## 6. Project Folder Structure

```text
wifi-csi-thesis/
│
├── esp32/
│   ├── transmitter/
│   └── receiver/
│
├── data/
│   ├── raw/
│   │   ├── empty/
│   │   └── walking/
│   └── processed/
│
├── scripts/
│   ├── serial_logger.py
│   ├── parse_csi.py
│   ├── plot_csi.py
│   ├── extract_features.py
│   └── train_baseline.py
│
├── models/
├── results/
├── notes/
└── Experiment.md
```

### উদাহরণ

```text
data/raw/empty/empty_01.txt
data/raw/walking/walking_01.txt
```

---

## 7. Phase 1 — ESP32-এর Exact Model Identify করা

Board-এর গায়ে লেখা model note করো। যেমন:

```text
ESP32-WROOM-32
ESP32-C3
ESP32-S3
ESP32-C6
```

ESP-IDF target board অনুযায়ী বদলাবে।

### উদাহরণ

Classic ESP32:

```bash
idf.py set-target esp32
```

ESP32-C3:

```bash
idf.py set-target esp32c3
```

ESP32-S3:

```bash
idf.py set-target esp32s3
```

---

## 8. Phase 2 — ESP-IDF Install এবং Basic Test

প্রথমে confirm করো:

- Board detect হচ্ছে
- USB serial কাজ করছে
- `idf.py build` কাজ করছে
- `idf.py flash` কাজ করছে
- `idf.py monitor` output দেখাচ্ছে

### উদাহরণ

```bash
idf.py set-target esp32
idf.py build
idf.py flash
idf.py monitor
```

Serial monitor চললে development environment ready।

---

## 9. Phase 3 — ESP-CSI Project Clone করা

```bash
git clone --recursive https://github.com/espressif/esp-csi.git
cd esp-csi
```

CSI sender এবং receiver example ব্যবহার করবে। সাধারণভাবে:

```text
examples/
└── get-started/
    ├── csi_send/
    └── csi_recv/
```

### উদাহরণ

```text
ESP32 #1 → csi_send
ESP32 #2 → csi_recv
```

---

## 10. Phase 4 — ESP32 #1-কে Transmitter বানানো

```bash
cd examples/get-started/csi_send
idf.py set-target esp32
idf.py build
idf.py flash
idf.py monitor
```

Board অন্য model হলে target বদলাবে।

Transmitter-এর কাজ:

```text
Repeated WiFi packet transmit করা
```

### উদাহরণ
Serial monitor-এ packet send status দেখা যাবে।

---

## 11. Phase 5 — ESP32 #2-কে CSI Receiver বানানো

```bash
cd examples/get-started/csi_recv
idf.py set-target esp32
idf.py build
idf.py flash
idf.py monitor
```

Receiver flow:

```text
WiFi packet receive
      ↓
CSI callback
      ↓
CSI buffer
      ↓
Serial output
```

### উদাহরণ

```text
[12, -3, 7, 21, -10, 4, ...]
```

Exact serial format example/version অনুযায়ী ভিন্ন হতে পারে।

---

## 12. CSI কী?

প্রতিটি subcarrier-এর channel response complex number হিসেবে ভাবা যায়:

\[
H_k = R_k + jI_k
\]

Amplitude:

\[
|H_k| = \sqrt{R_k^2 + I_k^2}
\]

Phase:

\[
\phi_k = \operatorname{atan2}(I_k, R_k)
\]

### উদাহরণ

```text
Real = 4
Imaginary = 3
Amplitude = 5
```

Python:

```python
import numpy as np

real = 4
imag = 3

amplitude = np.sqrt(real**2 + imag**2)
phase = np.arctan2(imag, real)
```

---

## 13. Phase 6 — Physical Setup

প্রথম experiment controlled রাখো:

```text
Distance: 1.5–3 meter
TX height: fixed
RX height: fixed
TX/RX position: fixed
Room: same
Furniture: same
```

### উদাহরণ

```text
ESP32 TX                           ESP32 RX
   📡  -----------------------------  📡
                    ↑
                  Person
```

TX-RX distance 2 meter রেখে মাঝখান দিয়ে হাঁটবে।

---

## 14. Phase 7 — প্রথম Dataset Design

প্রথমে দুই class:

```text
Class 0 = Empty Room
Class 1 = Person Walking
```

Static human presence দিয়ে শুরু না করে walking দিয়ে শুরু করা সহজ, কারণ movement-এর কারণে CSI variation বেশি পরিষ্কার হতে পারে।

### উদাহরণ

```text
empty_01.txt     → 60 sec
empty_02.txt     → 60 sec
walking_01.txt   → 60 sec
walking_02.txt   → 60 sec
```

প্রথম target:

```text
5 recordings × Empty
5 recordings × Walking
```

---

## 15. Data Collection Rules

প্রতিটি recording-এর সাথে metadata লিখবে:

- Experiment ID
- Date/time
- Room
- TX-RX distance
- Person ID
- Activity/Class
- Duration
- Furniture layout
- Notes

### উদাহরণ

```text
Experiment ID: E001
Class: Walking
Room: Bedroom
TX-RX Distance: 2 m
Duration: 60 sec
Person: P01
Furniture: Original
Notes: Normal walking
```

---

## 16. Phase 8 — Serial Data Save করা

Receiver USB দিয়ে laptop-এ থাকবে। Python `pyserial` ব্যবহার করে data save করতে পারো।

Windows port example:

```text
COM5
```

Linux:

```text
/dev/ttyUSB0
```

Basic logger:

```python
import serial
import time

PORT = "COM5"
BAUD = 115200
OUTPUT = "data/raw/empty/empty_01.txt"

ser = serial.Serial(PORT, BAUD, timeout=1)

with open(OUTPUT, "w", encoding="utf-8") as f:
    start = time.time()

    while time.time() - start < 60:
        line = ser.readline().decode(errors="ignore").strip()
        if line:
            timestamp = time.time()
            f.write(f"{timestamp},{line}\n")
            print(line)

ser.close()
```

### উদাহরণ
60 sec empty-room recording:

```text
data/raw/empty/empty_01.txt
```

---

## 17. Raw Data কখনো Overwrite করবে না

Rule:

```text
raw/       → Original data
processed/ → Parsed/cleaned data
```

### উদাহরণ

```text
raw/walking/walking_01.txt
```

থেকে:

```text
processed/walking/walking_01.csv
```

তৈরি হবে। Raw file delete করবে না।

---

## 18. Phase 9 — CSI Parse করা

Serial output থেকে useful field বের করবে:

```text
timestamp
RSSI
CSI length
CSI buffer
label
```

Target CSV:

```text
timestamp,rssi,label,csi
172000001,-46,0,"[12,-4,7,18,...]"
172000002,-47,0,"[11,-3,8,17,...]"
172000003,-51,1,"[25,9,-5,30,...]"
```

### উদাহরণ

```text
0 = Empty
1 = Walking
```

---

## 19. Phase 10 — CSI থেকে Amplitude

ধরি CSI array:

```python
csi = [3, 4, -2, 5, 1, -7]
```

Pair ধরে:

```text
(3,4), (-2,5), (1,-7)
```

Python:

```python
import numpy as np

csi = np.array([3, 4, -2, 5, 1, -7])

imag = csi[0::2]
real = csi[1::2]

amplitude = np.sqrt(real**2 + imag**2)
print(amplitude)
```

**নোট:** ESP32 CSI buffer-এর actual byte ordering/configuration confirm করে real/imag mapping final করতে হবে।

### উদাহরণ

```text
Real = 4
Imag = 3
Amplitude = 5
```

---

## 20. Phase 11 — CSI Visualization

Model train করার আগে graph দেখবে।

```python
import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv("data/processed/sample.csv")

plt.plot(df["amplitude"])
plt.xlabel("Sample")
plt.ylabel("Amplitude")
plt.title("CSI Amplitude")
plt.show()
```

### উদাহরণ
Conceptually:

```text
Empty:   ----__----___----__
Walking: --_/\/\___/\/\/\__
```

---

## 21. Phase 12 — Windowing

একটি packet দিয়ে classification না করে কয়েকটি packet একসাথে window বানাও।

ধরি প্রায় 100 packet/sec:

```text
1 second window ≈ 100 packet
```

### উদাহরণ

```text
Window 1 → packet 1–100
Window 2 → packet 101–200
Window 3 → packet 201–300
```

60 sec recording থেকে প্রায় 60টি 1-second window পাওয়া যেতে পারে।

---

## 22. Phase 13 — Feature Extraction

প্রথম model-এর জন্য simple statistical feature ব্যবহার করো:

- Mean
- Standard deviation
- Variance
- Minimum
- Maximum
- Median
- RSSI mean
- Amplitude mean
- Amplitude std

### উদাহরণ

```text
Mean amplitude = 13.4
Std amplitude  = 2.7
Variance       = 7.29
Min            = 8.1
Max            = 20.5
```

Feature vector:

```text
[13.4, 2.7, 7.29, 8.1, 20.5]
```

---

## 23. Phase 14 — ML Dataset তৈরি

Example:

```text
recording_id,mean,std,var,min,max,rssi_mean,label
empty_01,12.5,1.2,1.44,9.7,14.8,-46,0
empty_01,13.1,1.3,1.69,10.1,15.2,-47,0
walking_01,18.9,5.8,33.64,7.2,30.4,-52,1
walking_01,20.1,6.1,37.21,8.0,32.5,-51,1
```

### উদাহরণ

```text
0 = Empty
1 = Walking
```

---

## 24. Train/Test Split

প্রথমে 80/20 split concept শিখবে। তবে research-এর জন্য recording-wise split ভালো।

### ভালো split-এর উদাহরণ

```text
Train:
empty_01–04
walking_01–04

Test:
empty_05
walking_05
```

এতে একই recording-এর খুব কাছাকাছি window train এবং test দুটোতেই চলে যাওয়ার ঝুঁকি কমে।

---

## 25. Data Leakage থেকে সাবধান

একই continuous recording-এর adjacent window random ভাবে train/test-এ দিলে accuracy artificially বেশি দেখাতে পারে।

### উদাহরণ
ভুল:

```text
empty_01-এর কিছু window → Train
empty_01-এর অন্য কিছু window → Test
```

ভালো:

```text
empty_01–04 → Train
empty_05    → Test
```

---

## 26. Phase 15 — প্রথম ML Model: Random Forest

```python
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

features = pd.read_csv("data/processed/features.csv")

train_ids = [
    "empty_01", "empty_02", "empty_03", "empty_04",
    "walking_01", "walking_02", "walking_03", "walking_04"
]

test_ids = ["empty_05", "walking_05"]

train_df = features[features["recording_id"].isin(train_ids)]
test_df = features[features["recording_id"].isin(test_ids)]

feature_cols = ["mean", "std", "var", "min", "max", "rssi_mean"]

X_train = train_df[feature_cols]
y_train = train_df["label"]
X_test = test_df[feature_cols]
y_test = test_df["label"]

model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

pred = model.predict(X_test)

print("Accuracy:", accuracy_score(y_test, pred))
print(classification_report(y_test, pred))
print(confusion_matrix(y_test, pred))
```

### উদাহরণ

```text
Accuracy: 0.76
```

প্রথম demo-এর জন্য acceptable।

---

## 27. SVM Baseline

```python
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

model = make_pipeline(
    StandardScaler(),
    SVC(kernel="rbf")
)

model.fit(X_train, y_train)
pred = model.predict(X_test)
```

### উদাহরণ

```text
Random Forest = 76%
SVM           = 72%
```

তাহলে Random Forest প্রথম baseline হতে পারে।

---

## 28. Evaluation Metrics

শুধু Accuracy নয়, রাখবে:

- Accuracy
- Precision
- Recall
- F1-score
- Confusion Matrix
- TPR
- FPR

### উদাহরণ

```text
Accuracy  = 78%
Precision = 80%
Recall    = 75%
F1-score  = 77%
```

---

## 29. Model Save করা

```python
import joblib

joblib.dump(model, "models/random_forest_v1.joblib")
```

Load:

```python
model = joblib.load("models/random_forest_v1.joblib")
```

### উদাহরণ

```text
models/random_forest_v1.joblib
```

---

## 30. Phase 16 — Live Prediction Demo

Final demo flow:

```text
ESP32 Receiver
      ↓
Live CSI
      ↓
1-second buffer
      ↓
Feature extraction
      ↓
Saved model
      ↓
Prediction
```

### উদাহরণ

```text
Prediction: EMPTY
Prediction: EMPTY
Prediction: HUMAN
Prediction: HUMAN
```

---

## 31. Minimum Dataset Plan

| Class | Recordings | Duration/Recording |
|---|---:|---:|
| Empty | 5 | 60 sec |
| Walking | 5 | 60 sec |

Total:

```text
10 recordings ≈ 10 minutes data
```

### উদাহরণ

```text
empty_01.txt ... empty_05.txt
walking_01.txt ... walking_05.txt
```

---

## 32. Experiment Expand করার ধাপ

### Stage A — Empty vs Walking

```text
0 = Empty
1 = Walking
```

### Stage B — Empty vs Static Human Presence

মানুষ বসে থাকবে বা দাঁড়িয়ে থাকবে।

### Stage C — Activity Recognition

```text
Empty
Standing
Sitting
Walking
```

### Stage D — Different Person

```text
P01, P02, P03, P04, P05
```

### Stage E — Different Room

```text
Room A
Room B
```

### Stage F — Furniture Rearrangement

```text
Layout 1
Layout 2
```

### উদাহরণ

```text
Train: Room A + Layout 1 + P01–P04
Test:  Room B + Layout 2 + P05
```

এটাই পরে cross-environment robustness research-এর ভিত্তি হতে পারে।

---

## 33. Possible Thesis Research Question

> **একটি room-এ train করা WiFi CSI-based human sensing model কি অন্য room, different person এবং furniture rearrangement-এর পরেও ভালো performance বজায় রাখতে পারে?**

### উদাহরণ
Room A-তে train করে Room B-তে test করা।

---

## 34. Baseline-এর পরে Deep Learning

Progression:

```text
Random Forest
      ↓
SVM
      ↓
Simple MLP
      ↓
1D CNN
      ↓
CNN-LSTM
      ↓
Attention / Domain Adaptation
```

### উদাহরণ

```text
Random Forest cross-room = 65%
1D CNN cross-room        = 78%
```

এমন improvement meaningful research comparison হতে পারে।

---

## 35. Data Collection-এর সময় যা করবে না

- TX/RX বারবার সরাবে না
- Raw data overwrite করবে না
- Label mix করবে না
- একই recording train/test দুটোতে দেবে না
- Experiment condition না লিখে data collect করবে না
- প্রথমেই deep neural network দিয়ে শুরু করবে না
- প্রথম demo-তেই 99% accuracy আশা করবে না

### উদাহরণ
Walking recording-এর সময় কেউ door খুললে notes-এ লিখবে।

---

## 36. Reproducibility Template

প্রতিটি experiment-এর জন্য:

```text
Experiment ID:
Date:
Room:
TX board:
RX board:
ESP-IDF version:
Distance:
Height:
Duration:
Person ID:
Activity:
Furniture layout:
Raw file:
Processed file:
Model:
Metrics:
Notes:
```

### উদাহরণ

```text
Experiment ID: EXP-001
Room: Bedroom
Distance: 2 m
Person: P01
Activity: Walking
Duration: 60 sec
Raw: walking_01.txt
```

---

## 37. Git Workflow

Suggested commits:

```text
setup esp-idf and csi examples
add serial logger
add csi parser
add amplitude visualization
add feature extraction
train random forest baseline
```

`.gitignore` example:

```text
data/raw/
models/
__pycache__/
.venv/
```

### উদাহরণ
Code Git-এ থাকবে, কিন্তু বড় raw CSI dataset আলাদা রাখা যাবে।

---

## 38. Weekly Plan

### Week 1 — Hardware + CSI

```text
TX works
RX works
CSI appears in serial monitor
```

### Week 2 — Data Collection

```text
5 Empty + 5 Walking recordings
```

### Week 3 — Python Processing

```text
Parse CSI
Amplitude
Graph
Windowing
Features
```

### Week 4 — Baseline ML

```text
Random Forest
SVM
Metrics
```

### Week 5+ — Research Extension

```text
Different Person
Different Room
Furniture Change
Activity Recognition
```

### উদাহরণ
Week 4 শেষে Random Forest 74% হলেও next phase-এ যাওয়া যাবে।

---

## 39. প্রথম Demo-এর Final Flow

```text
[ESP32 TX]
     |
     | WiFi
     v
[Human / Empty]
     |
     v
[ESP32 RX]
     |
     | USB
     v
[Python Logger]
     |
     v
[CSI Parser]
     |
     v
[Amplitude]
     |
     v
[1 sec Windows]
     |
     v
[Features]
     |
     v
[Random Forest]
     |
     v
EMPTY / HUMAN
```

---

## 40. First Milestone Checklist

```text
[ ] দুই ESP32-এর exact model জানা
[ ] ESP-IDF install
[ ] দুই board flash করা যায়
[ ] Transmitter firmware কাজ করে
[ ] Receiver firmware কাজ করে
[ ] CSI serial output পাওয়া যায়
[ ] Serial data file-এ save করা যায়
[ ] Empty data collect
[ ] Walking data collect
[ ] CSI parse করা যায়
[ ] Amplitude বের করা যায়
[ ] CSI graph plot করা যায়
[ ] Feature dataset তৈরি
[ ] Random Forest train
[ ] Test prediction পাওয়া
[ ] Model save করা
```

---

## 41. এখনই কী করবে

এই মুহূর্তে Machine Learning দিয়ে শুরু করবে না। প্রথম immediate tasks:

```text
1. দুই ESP32-এর exact board model identify করা
2. ESP-IDF install করা
3. ESP-CSI repository clone করা
4. ESP32 #1-এ csi_send flash করা
5. ESP32 #2-এ csi_recv flash করা
6. Receiver serial monitor-এ CSI output confirm করা
```

তারপর:

```text
Serial → File → CSV → Plot
```

তারপর:

```text
CSV → Features → ML Model
```

---

## 42. First Version-এর Success Criteria

প্রথম version-এর target:

```text
Perfect research system নয়
Perfect accuracy নয়
Deep learning নয়
Publication-ready result নয়
```

Target:

> **নিজের দুই ESP32 দিয়ে WiFi CSI collect করা, dataset বানানো, signal visualize করা এবং simple ML model দিয়ে Empty বনাম Human/Walking classification-এর end-to-end demo তৈরি করা।**

### উদাহরণ
Demo শেষে terminal-এ যদি দেখা যায়:

```text
EMPTY
EMPTY
HUMAN
HUMAN
EMPTY
```

এবং তুমি data collection থেকে prediction পর্যন্ত explain করতে পারো, তাহলে first experiment সফল।

---

## 43. Thesis-এর দিকে পরবর্তী Evolution

```text
Simple Demo
   ↓
Presence Detection
   ↓
Activity Recognition
   ↓
Different Persons
   ↓
Different Rooms
   ↓
Furniture Rearrangement
   ↓
Cross-environment Generalization
   ↓
Improved ML/DL Model
   ↓
Thesis + Research Paper
```

### উদাহরণ
Final research direction হতে পারে:

> **Low-cost ESP32 CSI sensing system-এ environment change-এর কারণে performance drop কীভাবে কমানো যায়?**
