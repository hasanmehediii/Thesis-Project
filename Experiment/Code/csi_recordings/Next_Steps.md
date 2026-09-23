# WiFi CSI Human Detection — What To Do Next

এই document-এ বর্তমান ESP32 CSI experiment-এর পরবর্তী কাজগুলো ধাপে ধাপে দেওয়া হলো।

Goal:

```text
ESP32 CSI Collection
        ↓
Data Cleaning
        ↓
Feature Extraction
        ↓
Dataset Preparation
        ↓
Machine Learning
        ↓
Human Detection
```

---

# Step 1 — Fix Dataset Labels

প্রথমে dataset labeling ঠিক করতে হবে।

বর্তমান datasets:

```text
empty_room.csv
one_person_in_room.csv
```

Labels:

```text
empty_room.csv -> empty
one_person_in_room.csv -> person
```

`one_person_in_room.csv`-এ যদি `empty` label থাকে তাহলে সেটি `person` করতে হবে।

### Example

```text
Before:
RSSI,Amplitude,label
-61,30.2,empty

After:
RSSI,Amplitude,label
-61,30.2,person
```

---

# Step 2 — Collect More Data

শুধু একটি empty এবং একটি person recording machine learning-এর জন্য যথেষ্ট নয়।

একাধিক repeated experiment করতে হবে।

Recommended starting dataset:

```text
Empty Room:
10 recordings × 1 minute

Person Present:
10 recordings × 1 minute
```

Total:

```text
20 minutes CSI data
```

আরও বেশি data collect করতে পারলে আরও ভালো।

---

# Step 3 — Keep ESP32 Positions Fixed

প্রতিবার transmitter এবং receiver-এর position একই রাখতে হবে।

উদাহরণ:

```text
ESP32 TX
   |
   | 3 meter
   |
ESP32 RX
```

Table height, antenna direction এবং distance পরিবর্তন না করাই ভালো।

কারণ ESP32-এর position পরিবর্তন করলে CSI-তে বড় পরিবর্তন হতে পারে, যা model ভুলভাবে human activity হিসেবে শিখতে পারে।

---

# Step 4 — Start With Controlled Classes

প্রথমে অনেক activity একসাথে mix না করে সহজ classes collect করো।

Recommended experiment classes:

```text
Class 0 = Empty Room
Class 1 = Person Sitting
Class 2 = Person Walking
```

পরবর্তীতে যোগ করতে পারো:

```text
Standing
Hand Movement
Lying Down
Multiple Persons
```

---

# Step 5 — Separate Presence Detection From Activity Detection

প্রথম model-এর task খুব simple রাখো:

```text
Empty
vs
Person Present
```

অর্থাৎ binary classification।

### Example

```text
Input:
CSI features

Output:
0 -> Empty
1 -> Person
```

এটি কাজ করার পর activity classification করা যাবে।

---

# Step 6 — Record Multiple Sessions

একই session-এর continuous data train/test-এ ভাগ করলে model overly optimistic result দিতে পারে।

তাই আলাদা session collect করা ভালো।

Example:

```text
empty_01.csv
empty_02.csv
empty_03.csv

person_01.csv
person_02.csv
person_03.csv
```

Different times-এও experiment করো।

যেমন:

```text
Morning
Afternoon
Night
```

এতে environment variation capture হবে।

---

# Step 7 — Clean CSI Data

Raw CSI সরাসরি model-এ না দিয়ে preprocessing করতে হবে।

Potential preprocessing:

```text
Remove invalid samples
Remove first invalid CSI word if required
Handle missing rows
Remove obvious outliers
Normalize amplitudes
```

`first_word_invalid` field বিশেষভাবে verify করা প্রয়োজন।

---

# Step 8 — Use Sliding Windows

Machine learning-এর জন্য প্রতিটি individual CSI packet ব্যবহার না করে কয়েক সেকেন্ডের data group করা ভালো।

Example:

```text
Window Size = 2 seconds
```

যদি প্রতি second-এ 5 CSI packet পাওয়া যায়:

```text
2 seconds
= 10 CSI samples
```

এই 10 sample থেকে features বের করা হবে।

---

# Step 9 — Extract Simple Features

প্রথম model-এর জন্য complicated deep learning দরকার নেই।

প্রতি window থেকে simple statistical features বের করতে পারো।

Recommended features:

```text
RSSI Mean
RSSI Standard Deviation
RSSI Minimum
RSSI Maximum

CSI Amplitude Mean
CSI Amplitude Standard Deviation
CSI Amplitude Minimum
CSI Amplitude Maximum
```

Example feature row:

```text
rssi_mean = -60.2
rssi_std = 2.1
amp_mean = 30.8
amp_std = 3.0
label = person
```

এইভাবে raw CSI data থেকে নতুন ML dataset তৈরি হবে।

---

# Step 10 — Create ML Dataset

Final ML dataset এমন হতে পারে:

```csv
rssi_mean,rssi_std,amp_mean,amp_std,label
-56.4,0.8,32.6,3.5,empty
-56.8,0.9,32.1,3.7,empty
-60.1,2.3,30.8,2.9,person
-61.0,2.0,30.3,3.1,person
```

প্রতিটি row একটি time window represent করবে।

---

# Step 11 — Visualize Features

Model train করার আগে graph তৈরি করো।

বিশেষভাবে compare করো:

```text
RSSI Mean
RSSI Standard Deviation
CSI Amplitude Mean
CSI Amplitude Standard Deviation
```

Example:

```text
RSSI STD

Empty:
0.6
0.8
0.9

Person:
1.8
2.4
2.1
```

যদি দুই class-এর feature distribution আলাদা হয়, classification easier হবে।

---

# Step 12 — Train a Simple Model First

তোমার laptop-এর জন্য heavy GPU model দরকার নেই।

প্রথমে CPU-friendly model ব্যবহার করো।

Recommended order:

```text
1. Logistic Regression
2. Decision Tree
3. Random Forest
4. SVM
```

শুরুতে Logistic Regression বা Random Forest যথেষ্ট।

---

# Step 13 — Split Dataset Correctly

Dataset সাধারণভাবে:

```text
70% Training
15% Validation
15% Testing
```

অথবা:

```text
80% Training
20% Testing
```

কিন্তু একই recording-এর adjacent windows train এবং test-এ না দেওয়াই ভালো।

Better:

```text
Training:
empty_01 ... empty_08
person_01 ... person_08

Testing:
empty_09, empty_10
person_09, person_10
```

এতে model সত্যিই নতুন recording detect করতে পারছে কিনা বোঝা যাবে।

---

# Step 14 — Evaluate Model

শুধু accuracy দেখলেই হবে না।

দেখো:

```text
Accuracy
Precision
Recall
F1-score
Confusion Matrix
```

Example confusion matrix:

```text
                Predicted
              Empty Person

Actual Empty    45     5
Actual Person    4    46
```

এখানে model বেশিরভাগ sample সঠিকভাবে classify করছে।

---

# Step 15 — Test Different Human Positions

Model কাজ করলে person-এর বিভিন্ন position test করো।

Example:

```text
Person near TX
Person near RX
Person between TX and RX
Person beside the signal path
```

এতে বুঝতে পারবে detection system কোন location-এ বেশি sensitive।

---

# Step 16 — Test Stationary Person

এটি খুব গুরুত্বপূর্ণ।

বর্তমান person experiment-এ walking, sitting, hand movement ছিল।

Movement detection তুলনামূলক সহজ হতে পারে।

কিন্তু পরীক্ষা করতে হবে:

```text
Empty Room
vs
Person Sitting Completely Still
```

যদি stationary person detect করা যায়, তাহলে project আরও interesting হবে।

---

# Step 17 — Suggested Experiment Structure

পরবর্তী data collection এভাবে করতে পারো:

```text
Experiment A
Empty Room
1 minute × 10

Experiment B
Person Sitting Still
1 minute × 10

Experiment C
Person Walking
1 minute × 10
```

Total:

```text
30 recordings
≈ 30 minutes
```

---

# Step 18 — First ML Goal

প্রথম target:

> Detect whether the room is empty or contains a person.

Pipeline:

```text
ESP32 TX
      ↓
WiFi Signal
      ↓
Human / Environment
      ↓
ESP32 RX
      ↓
CSI Data
      ↓
Feature Extraction
      ↓
Machine Learning Model
      ↓
Empty / Person
```

---

# Recommended Folder Structure

Project folder এভাবে organize করতে পারো:

```text
Experiment/
│
├── Data/
│   ├── Raw/
│   │   ├── empty/
│   │   ├── sitting/
│   │   └── walking/
│   │
│   └── Processed/
│
├── Code/
│   ├── csi_visualizer.py
│   ├── preprocess.py
│   ├── feature_extraction.py
│   └── train_model.py
│
├── Models/
│
├── Results/
│
└── Documentation/
    ├── Result_Analysis.md
    └── Next_Steps.md
```

---

# Immediate Next Task

এখন সবচেয়ে ভালো next experiment হবে:

```text
1. ESP32 TX/RX position fixed রাখো।

2. Empty room:
   1 minute × 5 recordings

3. Person sitting completely still:
   1 minute × 5 recordings

4. Person walking:
   1 minute × 5 recordings

5. Files আলাদা নামে save করো।

6. এরপর সব CSV একসাথে analyze করো।
```

Example filename:

```text
empty_01.csv
empty_02.csv
empty_03.csv
empty_04.csv
empty_05.csv

sitting_01.csv
sitting_02.csv
...

walking_01.csv
walking_02.csv
...
```

এটি complete হলে পরবর্তী major step হবে:

**CSV preprocessing → feature extraction → first binary ML model training.**
