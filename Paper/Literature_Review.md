# Literature Review: WiFi CSI Based Human Sensing and AI

> **Level:** Undergraduate thesis preparation  
> **Main Area:** WiFi Channel State Information (CSI), Human Sensing, Machine Learning / Deep Learning  
> **Purpose:** এই নোটের লক্ষ্য হলো প্রতিটি paper-এর problem, method, result এবং research gap দ্রুত তুলনা করা।

---

## 1. Common Research Pipeline

এই papers-গুলোর বেশিরভাগের common pipeline:

```text
WiFi Transmitter
      ↓
Human / Environment
      ↓
WiFi Receiver
      ↓
CSI Data (Amplitude / Phase)
      ↓
Preprocessing / Denoising
      ↓
Feature Extraction
      ↓
Machine Learning / Deep Learning
      ↓
Prediction / Classification
```

### Example

```text
CSI Pattern → Model → Person Present / Absent
```

---

## 2. Literature Review Table

| No. | Paper / Resource | Year | Main Problem | CSI / Input | Hardware / Dataset | Preprocessing / Feature Processing | AI / ML Method | Main Result | Limitation / Research Gap | What I Should Learn |
|---|---|---:|---|---|---|---|---|---|---|---|
| 1 | **Pulse-Fi: A Low-Cost System for Accurate Heart Rate Monitoring Using Wi-Fi Channel State Information** | 2025 | WiFi signal ব্যবহার করে contactless heart-rate estimation | Primarily WiFi CSI amplitude sequences | ESP32-based local dataset (ESP-HR-CSI) এবং Raspberry Pi based EHealth dataset; EHealth dataset-এ 118 participants এবং multiple positions | CSI signal processing ও temporal windowing | Lightweight LSTM | Authors report very low heart-rate estimation error and show that a compact model can work with low-cost WiFi hardware | Heartbeat-induced signal খুব subtle; movement, environment, positioning এবং generalization challenging; accurate ground-truth HR sensor দরকার | CSI দিয়ে regression কীভাবে করা যায়, time-series windowing, LSTM, ground-truth collection |
| 2 | **Measuring Heart Rate Using Wi-Fi — Nick Bild (Hackster practical reproduction)** | 2025 | Pulse-Fi idea practical ESP32 setup দিয়ে reproduce করা | Sequential CSI packets | 2× ESP32-class boards + MAX30102 HR sensor + Arduino Nano 33 IoT for ground truth | Pulse-Fi inspired processing; sliding windows of 100 CSI packets | 2-layer LSTM + Dense layers | Demonstrates an accessible experimental pipeline that produces HR predictions | Peer-reviewed paper নয়; author explicitly notes implementation may not exactly reproduce Pulse-Fi; not a medical device | ESP32 CSI collection, serial data logging, pairing CSI with labels, training/inference pipeline |
| 3 | **Human Biometric Signals Monitoring based on WiFi Channel State Information using Deep Learning** | 2022 | Heart rate, respiration rate এবং sleep stage contactlessly estimate/classify করা | CSI amplitude + phase | Pair of WiFi devices; experimentally collected CSI | Signal preparation followed by learning from amplitude and phase | Single-input multi-output CNN for HR/respiration; deep models for sleep-stage classification | Authors report high estimation/classification performance in their experimental setting | Performance environment/LOS-NLOS conditions-এর উপর depend করতে পারে; multiple physiological targets problemটাকে complex করে | Multi-output learning, CNN, amplitude vs phase, physiological sensing |
| 4 | **Elderly and Visually Impaired Indoor Activity Monitoring based on Wi-Fi and Deep Hybrid Convolutional Neural Network (Wi-Sense)** | 2023 | Indoor human activity recognition for assisted living | WiFi CSI | CSI collected for activities such as walking, tripping/falling-related movement and sitting | Signal processing + feature extraction / environment-independent fingerprint idea | Deep Hybrid CNN (DHCNN) | Authors report around 99% average activity-recognition accuracy in evaluated experiments | Environmental variation remains a major challenge; real-world generalization is harder than controlled experiments | Human Activity Recognition (HAR), multi-class classification, robust features, CNN-based sensing |
| 5 | **WiFi-based Non-contact Human Presence Detection Technology** | 2024 | Room/area-তে human presence detect করা | CSI containing amplitude/phase-related channel information | 1 TX antenna + 3 RX antennas using WiFi NICs; occupied/unoccupied datasets | Low-pass filtering, wavelet denoising, feature extraction | Neural-network-based feature extraction + machine-learning classification | Paper reports sensing accuracy up to about 99% in its experimental setup | Mainly single-person presence; does not solve detailed actions or simultaneous multi-person sensing; robustness/universality remains important | Binary classification, denoising, feature extraction, TPR/FPR evaluation |
| 6 | **WhoFi: Deep Person Re-Identification via Wi-Fi Channel Signal Encoding** | 2025 | WiFi CSI থেকে specific person re-identification | CSI-based biometric representation | NTU-Fi public dataset | CSI signal encoding and learned biometric feature representation | Transformer-based DNN with metric/representation learning | Authors report competitive person re-identification performance on NTU-Fi | Much harder than presence/activity detection; identity generalization, dataset size, environment changes and representation learning are challenging | Transformer, embeddings, metric learning, person re-identification |

---

## 3. Paper-by-Paper Short Notes

### 3.1 Pulse-Fi

**Research Question:** Camera বা wearable ছাড়া WiFi CSI দিয়ে heart rate estimate করা যায় কি?

**Core idea:**

```text
Heartbeat → tiny body/chest movement → WiFi channel changes
         → CSI sequence → preprocessing → LSTM → BPM
```

**Example:**

```text
100 CSI packets → LSTM → 78 BPM
```

**Important learning:** এটি একটি **time-series regression** problem।

**Research gap to notice:** Movement এবং environmental change-এর মধ্যে tiny heartbeat signal আলাদা করা কঠিন।

---

### 3.2 Human Biometric Signals Monitoring

**Research Question:** একই WiFi CSI থেকে multiple biometric signals estimate করা যায় কি?

**Core idea:** CSI amplitude এবং phase neural network-এ দিয়ে heart rate ও respiration estimate করা এবং sleep stages classify করা।

**Example:**

```text
CSI Amplitude + Phase
          ↓
         CNN
       ↙     ↘
Heart Rate   Respiration Rate
```

**Important learning:** এটি **multi-output learning**-এর example।

---

### 3.3 Wi-Sense / Elderly Activity Monitoring

**Research Question:** WiFi CSI দিয়ে elderly/indoor activities চিনতে পারা যায় কি?

**Example classes:**

```text
Walking
Sitting
Standing / movement-related activity
Fall/trip-related motion
```

**Example:**

```text
CSI time series → DHCNN → "Walking"
```

**Important learning:** এটি **multi-class classification / Human Activity Recognition (HAR)**।

---

### 3.4 Human Presence Detection

**Research Question:** কোনো room-এ মানুষ আছে কি না CSI দিয়ে বোঝা যায় কি?

**Pipeline:**

```text
Raw CSI
   ↓
Filtering
   ↓
Denoising
   ↓
Feature Extraction
   ↓
Classifier
   ↓
Present / Absent
```

**Example:**

```text
Sample A → 0 = Empty
Sample B → 1 = Person Present
```

**Important learning:** Beginner হিসেবে এটি সবচেয়ে straightforward **binary classification** problemগুলোর একটি।

---

### 3.5 WhoFi

**Research Question:** শুধু মানুষ আছে কি না নয়—CSI থেকে সেই মানুষটি কে, সেটাও identify করা যায় কি?

**Pipeline:**

```text
CSI → Transformer Encoder → Embedding / Signature → Identity Matching
```

**Example:**

```text
Unknown CSI → embedding → compare with known embeddings → Person B
```

**Important learning:** Presence detection-এর তুলনায় এটি অনেক advanced representation-learning problem।

---

## 4. Cross-Paper Comparison

| Task | Output Type | Relative Difficulty for Beginner | Extra Ground Truth Needed? | Good for 2-ESP32 Prototype? |
|---|---|---|---|---|
| Human Presence Detection | Binary classification | Low–Medium | Simple manual labels | **Yes** |
| Basic Activity Recognition | Multi-class classification | Medium | Activity labels | **Yes** |
| Respiration Detection | Regression / signal estimation | Medium–High | Reference respiration measurement strongly preferred | Possible |
| Heart Rate Estimation | Regression | High | **Yes — reliable HR sensor** | Possible, but harder |
| Person Re-identification | Metric learning / identification | High | Person identity + larger dataset | Possible experimentally, but not ideal first target |

---

## 5. Research Gaps Seen Across the Papers

1. **Environment dependency** — room, furniture, distance বা orientation বদলালে CSI pattern বদলে যায়।
2. **Cross-person generalization** — একটি বা কয়েকজনের data-তে train করা model নতুন মানুষের জন্য equally ভালো নাও হতে পারে।
3. **Cross-position generalization** — user-এর position বা TX/RX position পরিবর্তন হলে accuracy কমতে পারে।
4. **Small / private datasets** — অনেক paper-এর dataset সীমিত এবং সব dataset/code public নয়।
5. **Multi-person sensing** — একাধিক মানুষের ক্ষেত্রে signal interpretation কঠিন।
6. **Movement interference** — breathing/heart-rate-এর মতো subtle signal বড় body movement দ্বারা easily masked হয়।
7. **Low-cost edge deployment** — large model-এর বদলে ESP32-friendly lightweight model useful research direction।

### Example Research Gap

```text
Model works well in Room A
        ↓
Move TX/RX or furniture
        ↓
Accuracy drops
```

এখানে research question হতে পারে:

> "How can a low-cost ESP32-based WiFi CSI sensing system remain accurate under different positions or room configurations?"

---

## 6. Recommended Undergraduate Direction

### Suggested Working Topic

**Low-Cost ESP32-Based WiFi CSI Human Presence and Basic Activity Recognition Using Lightweight Machine Learning**

আরও thesis-style title:

> **Lightweight and Environment-Aware Human Presence and Activity Recognition Using WiFi CSI on Low-Cost ESP32 Devices**

### Why this direction is suitable

- 2 ESP32 দিয়েই transmitter/receiver prototype করা যায়।
- প্রথমে খুব simple **empty vs occupied** classification দিয়ে শুরু করা যায়।
- এরপর **sitting / standing / walking** যোগ করে multi-class problem করা যায়।
- Large GPU ছাড়াও classical ML এবং small neural-network models train করা সম্ভব।
- Existing literature-এর clear limitation — **environment robustness** — নিয়ে experiment করা যায়।
- কাজটিকে ধাপে ধাপে harder করা যায়; শুরুতেই heart-rate-level subtle sensing solve করতে হয় না।

### Example Experimental Progression

```text
Phase 1:
Empty vs Person

Phase 2:
Empty / Sitting / Standing / Walking

Phase 3:
Different TX-RX distances and human positions

Phase 4:
Compare models:
SVM / Random Forest / MLP / Small CNN or LSTM

Phase 5:
Test generalization in a changed room configuration
```

---

## 7. Questions to Answer While Reading Every New Paper

| Question | My Note |
|---|---|
| What exact problem is being solved? | |
| Why is WiFi CSI useful here? | |
| What hardware is used? | |
| How is CSI collected? | |
| Is amplitude, phase, or both used? | |
| What preprocessing is applied? | |
| What features are extracted? | |
| Which ML/DL model is used? | |
| What dataset / number of subjects is used? | |
| What metrics are reported? | |
| What is the strongest result? | |
| What are the limitations? | |
| Is code/data publicly available? | |
| What can I reproduce with ESP32? | |
| What possible research gap do I see? | |

---

## 8. Suggested Reading Order

1. UCSC Pulse-Fi overview / news
2. Hackster practical Pulse-Fi implementation
3. WiFi-based Human Presence Detection (2024)
4. Pulse-Fi research paper (2025)
5. Human Biometric Signals Monitoring (2022)
6. Wi-Sense / Elderly Activity Monitoring (2023)
7. WhoFi (2025)

---

## 9. What I Can Tell My Supervisor About My Interest

A concise way to describe the current interest:

> I am interested in WiFi CSI based device-free human sensing. For an undergraduate thesis, I would like to start with a low-cost ESP32 transmitter-receiver setup and investigate human presence and basic activity recognition using lightweight machine-learning models. After building a reliable baseline, I am particularly interested in testing how well the system generalizes when the person's position, transmitter-receiver distance, or room environment changes. Later, if the setup and data quality are good enough, the work could be extended toward respiration or other vital-sign sensing.

---

## 10. Sources Provided / Reviewed

- Pulse-Fi / IEEE link: https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=11096342
- Pulse-Fi PDF mirror / UCSC: https://news.ucsc.edu/wp-content/uploads/2025/08/Pulse_Fi_short_paper_iotdcoss.pdf
- UCSC Pulse-Fi overview: https://news.ucsc.edu/2025/09/pulse-fi-wifi-heart-rate/
- Practical Pulse-Fi reproduction: https://www.hackster.io/nickbild/measuring-heart-rate-using-wi-fi-e61743
- Human Biometric Signals Monitoring: https://arxiv.org/abs/2203.03980
- Wi-Sense / Elderly Activity Monitoring: https://www.nature.com/articles/s41598-023-48860-5
- WiFi Human Presence Detection: https://www.nature.com/articles/s41598-024-54077-x
- WhoFi: https://arxiv.org/abs/2507.12869
- ESP32 official CSI documentation: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/wifi-driver/wifi-vendor-features.html
- Espressif ESP-CSI examples: https://github.com/espressif/esp-csi

---

## 11. One-Line Summary

> **Start simple: collect reliable CSI → solve presence detection → add activities → test robustness → only then move toward subtle vital-sign sensing.**
