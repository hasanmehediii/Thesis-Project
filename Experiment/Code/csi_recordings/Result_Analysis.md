# WiFi CSI Experiment Result Analysis

## Experiment Overview

এই পরীক্ষায় দুটি আলাদা condition-এ প্রায় ১ মিনিট করে CSI data collect করা হয়েছে:

1. **Empty Room**
   - Room-এর furniture আগের মতোই ছিল।
   - কোনো মানুষ ছিল না।

2. **One Person in Room**
   - একই room এবং একই furniture ছিল।
   - একজন মানুষ room-এর ভিতরে বিভিন্ন activity করেছে:
     - হাঁটা
     - বসা
     - হাত ওঠানো
     - সাধারণ body movement

এই analysis-এর উদ্দেশ্য ছিল দেখতে, মানুষের উপস্থিতি এবং movement-এর কারণে WiFi CSI/RSSI data-তে কোনো measurable পরিবর্তন পাওয়া যায় কি না।

---

## Dataset Summary

| Metric | Empty Room | One Person in Room |
|---|---:|---:|
| CSI Samples | 290 | 301 |
| Recording Duration | ~61.3 sec | ~61.8 sec |
| Mean RSSI | -56.47 dBm | -59.95 dBm |
| RSSI Standard Deviation | 0.77 | 2.28 |
| Mean CSI Amplitude | 32.59 | 30.90 |
| CSI Amplitude Standard Deviation | 3.62 | 2.83 |

---

# Key Findings

## 1. Mean RSSI Decreased

Empty room-এ average RSSI ছিল:

`-56.47 dBm`

Person present অবস্থায় average RSSI ছিল:

`-59.95 dBm`

Difference:

`-59.95 - (-56.47) = -3.48 dB`

অর্থাৎ, একজন মানুষ room-এ থাকার সময় signal strength প্রায় **3.48 dB কমেছে**।

### Possible Reason

মানুষের শরীর WiFi signal-এর কিছু অংশ absorb, reflect এবং scatter করতে পারে।

ফলে transmitter থেকে receiver পর্যন্ত signal propagation path পরিবর্তিত হতে পারে।

### Example

Empty Room:

`TX ---------> RX`

Person Present:

`TX -----> Person -----> RX`

এখানে person-এর কারণে direct path এবং reflected paths পরিবর্তিত হতে পারে।

---

## 2. RSSI Variation Increased Significantly

Empty Room RSSI standard deviation:

`0.77`

Person Present RSSI standard deviation:

`2.28`

Ratio:

`2.28 / 0.77 ≈ 2.96`

অর্থাৎ মানুষের উপস্থিতিতে RSSI variation প্রায় **3 গুণ** হয়েছে।

এই result গুরুত্বপূর্ণ, কারণ শুধু average RSSI নয়, signal-এর variation-ও human activity detect করার জন্য useful feature হতে পারে।

### Example

Empty room RSSI হতে পারে:

```text
-56
-57
-56
-56
-57
```

Person moving অবস্থায় হতে পারে:

```text
-57
-61
-58
-63
-59
```

দ্বিতীয় ক্ষেত্রে signal বেশি fluctuate করছে।

---

## 3. Mean CSI Amplitude Decreased

Empty Room Mean CSI Amplitude:

`32.59`

Person Present Mean CSI Amplitude:

`30.90`

Difference:

`32.59 - 30.90 = 1.69`

Percentage decrease approximately:

`(1.69 / 32.59) × 100 ≈ 5.2%`

অর্থাৎ person present অবস্থায় average CSI amplitude প্রায় **5.2% কমেছে**।

এটি indicate করতে পারে যে মানুষের উপস্থিতি WiFi multipath environment-এ measurable effect তৈরি করছে।

---

## 4. CSI Amplitude Standard Deviation Decreased

Empty Room:

`3.62`

Person Present:

`2.83`

এক্ষেত্রে person present অবস্থায় amplitude standard deviation বেড়ে যাওয়ার পরিবর্তে কিছুটা কমেছে।

এটি দেখায় যে একটি single feature-এর উপর নির্ভর করে human detection করা ঠিক হবে না।

পরবর্তীতে multiple CSI features একসাথে ব্যবহার করা উচিত।

উদাহরণ:

- Mean amplitude
- Amplitude variance
- RSSI
- RSSI standard deviation
- Subcarrier-wise amplitude
- Temporal variation

---

# Important Observation: Label Problem

`one_person_in_room.csv` dataset-এ label column-এর samples-এ `empty` label পাওয়া গেছে।

কিন্তু এই dataset আসলে person-present experiment।

সুতরাং model training-এর আগে label ঠিক করতে হবে।

Correct labels হওয়া উচিত:

```text
empty_room.csv -> empty
one_person_in_room.csv -> person
```

ভুল label দিয়ে model train করলে model ভুল relationship শিখবে।

### Example

Wrong:

```text
RSSI = -62 -> empty
```

Correct:

```text
RSSI = -62 -> person
```

---

# first_word_invalid Observation

দুই dataset-এই `first_word_invalid = 1` পাওয়া গেছে।

ESP32 CSI processing-এর সময় প্রথম CSI word invalid হলে সেটি processing থেকে বাদ দেওয়া উচিত কিনা তা CSI library/ESP-IDF configuration অনুযায়ী verify করা প্রয়োজন।

পরবর্তী preprocessing stage-এ এই field carefully handle করতে হবে।

---

# Simple RSSI Threshold Observation

এই দুইটি recording-এর মধ্যে একটি interesting difference দেখা গেছে।

`RSSI <= -59 dBm`

condition-এর ক্ষেত্রে:

- Empty Room: প্রায় `0%`
- One Person Room: প্রায় `74.4%`

অর্থাৎ বর্তমান experiment-এ low RSSI values person-present recording-এ অনেক বেশি পাওয়া গেছে।

তবে এটি এখনই reliable detection rule নয়।

কারণ dataset খুব ছোট এবং মাত্র দুটি experiment session আছে।

### Example

এখন এমন rule বানানো tempting হতে পারে:

```python
if rssi <= -59:
    person = True
```

কিন্তু অন্য দিনে router interference, ESP32 position, WiFi traffic বা environment change হলে এই rule fail করতে পারে।

---

# Conclusion

এই experiment থেকে **মানুষের উপস্থিতি এবং movement-এর কারণে WiFi signal-এ measurable change পাওয়া গেছে**।

বিশেষভাবে:

- Mean RSSI কমেছে
- RSSI variation অনেক বেড়েছে
- Mean CSI amplitude কমেছে
- CSI signal characteristics পরিবর্তিত হয়েছে

সবচেয়ে noticeable result হলো:

> Person present অবস্থায় RSSI standard deviation empty room-এর তুলনায় প্রায় 3 গুণ বেশি।

এটি human presence/movement detection-এর জন্য একটি promising feature হতে পারে।

তবে এখনো dataset খুব ছোট।

এই result থেকে বলা যায়:

**ESP32 CSI ব্যবহার করে human presence/activity detection experiment চালিয়ে যাওয়া যুক্তিযুক্ত।**

কিন্তু reliable machine learning model বানানোর আগে আরও controlled এবং repeated data collection প্রয়োজন।
