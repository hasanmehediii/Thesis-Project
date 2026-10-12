# WiFi CSI Human Presence Detection using Home Router + ESP32

### Process ও architecture বোঝার জন্য

- [Espressif code, channel estimation ও algorithm-এর বাংলা ব্যাখ্যা](CodeExplain_Bangla.md)
- [Mermaid architecture, packet sequence ও acquisition flowchart](Architecture_Bangla.md)
- [Supervisor-এর জন্য ৩০-slide বাংলা presentation ও speaker notes](Presentation/README.md)
- [English LaTeX report: Espressif ও তিনটি company-এর algorithm comparison](Algorithm-Comparison/README.md)

এই README এমনভাবে লেখা হয়েছে যাতে নতুন কোনো teammate **একদম শুরু থেকে** project setup করতে পারে।

এই project-এ আলাদা ESP32 transmitter ব্যবহার করা হয় না।  
**Home WiFi Router transmitter হিসেবে কাজ করে** এবং একটি **ESP32-WROOM-32 CSI receiver** হিসেবে কাজ করে।

---

## 1. Project Goal

লক্ষ্য হলো WiFi CSI (Channel State Information) ব্যবহার করে room-এর মধ্যে:

- Empty room
- Person present
- Different participants
- পরে activity যেমন walking / sitting

এর মধ্যে signal difference observe করা।

### Example

```text
TP-Link Router
      ↓
   WiFi Signal
      ↓
ESP32-WROOM-32
      ↓
   CSI_DATA
      ↓
Python Script
      ↓
CSV Dataset
      ↓
Visualization / ML
```

---

# 2. Hardware Needed

- 1 × ESP32-WROOM-32 development board
- 1 × WiFi Router (2.4 GHz)
- 1 × USB data cable
- 1 × Windows laptop / desktop

এই experiment-এ TP-Link router ব্যবহার করা হয়েছে।

### Important

ESP32-WROOM-32 সাধারণত **2.4 GHz WiFi** ব্যবহার করে।  
Router-এর 2.4 GHz network ব্যবহার করতে হবে।

---

# 3. Software Needed

Install:

- Git
- Python 3
- Visual Studio Code
- ESP-IDF
- ESP-CSI repository

আমাদের setup-এ **ESP-IDF v5.5** ব্যবহার করা হয়েছে।

> ESP-IDF 6.1 দিয়ে `esp_csi_gain_ctrl` component build problem হয়েছিল।  
> তাই এই project-এর জন্য v5.5 ব্যবহার করাই recommended।

---

# 4. Install ESP-IDF v5.5

PowerShell খুলে:

```powershell
cd D:\esp
```

ESP-IDF clone করো:

```powershell
git clone -b v5.5 --recursive https://github.com/espressif/esp-idf.git D:\esp\v5.5\esp-idf
```

তারপর:

```powershell
cd D:\esp\v5.5\esp-idf
```

Install tools:

```powershell
.\install.ps1 esp32
```

Install complete হলে:

```powershell
.\export.ps1
```

Check:

```powershell
echo $env:IDF_PATH
```

Expected:

```text
D:\esp\v5.5\esp-idf
```

### Example

প্রতিবার নতুন PowerShell খুললে আবার চালাতে হতে পারে:

```powershell
cd D:\esp\v5.5\esp-idf
.\export.ps1
```

---

# 5. Clone ESP-CSI Repository

Project folder-এ যাও:

```powershell
cd D:\Human-Detection-with-WiFi
```

Clone:

```powershell
git clone https://github.com/espressif/esp-csi.git
```

তারপর Router CSI example-এ যাও:

```powershell
cd D:\Human-Detection-with-WiFi\esp-csi\examples\get-started\csi_recv_router
```

---

# 6. Set ESP32 Target

Run:

```powershell
idf.py set-target esp32
```

ESP32-WROOM-32-এর জন্য target:

```text
esp32
```

---

# 7. Configure WiFi

Run:

```powershell
idf.py menuconfig
```

Menu থেকে:

```text
Example Connection Configuration
```

এ ঢুকো।

Set করো:

```text
WiFi SSID
WiFi Password
```

Router-এর **2.4 GHz WiFi** credentials ব্যবহার করবে।

### Example

```text
SSID     : TP-Link_1234
Password : mypassword123
```

Save:

```text
S
```

Quit:

```text
Q
```

---

# 8. Recommended Serial Baud Rate

ESP-CSI example default-এ high baud rate ব্যবহার করতে পারে।

আমাদের CH340 based ESP32 board-এ `921600` baud-এ serial output garbage হয়েছিল।

তাই আমরা console baud:

```text
115200
```

ব্যবহার করেছি।

`menuconfig`-এ search করো:

```text
ESP_CONSOLE_UART_BAUDRATE
```

Set:

```text
115200
```

Save এবং Quit করো।

### Example

Check করতে:

```powershell
Select-String -Path .\sdkconfig -Pattern "CONFIG_ESP_CONSOLE_UART_BAUDRATE"
```

Expected:

```text
CONFIG_ESP_CONSOLE_UART_BAUDRATE=115200
```

---

# 9. Fix ESP-IDF Submodules if Needed

Build-এর সময় যদি error আসে:

```text
micro-ecc/uECC.c: No such file or directory
```

তাহলে:

```powershell
cd D:\esp\v5.5\esp-idf
```

Run:

```powershell
git submodule sync --recursive
git submodule update --init --recursive
```

Check:

```powershell
Test-Path .\components\bootloader\subproject\components\micro-ecc\micro-ecc\uECC.c
```

Expected:

```text
True
```

তারপর CSI project-এ ফিরে যাও।

---

# 10. Build Project

Go to:

```powershell
cd D:\Human-Detection-with-WiFi\esp-csi\examples\get-started\csi_recv_router
```

Clean old build if needed:

```powershell
idf.py fullclean
```

Build:

```powershell
idf.py build
```

Successful হলে শেষে দেখাবে:

```text
Project build complete.
```

---

# 11. Detect ESP32 COM Port

ESP32 USB দিয়ে connect করো।

PowerShell:

```powershell
Get-PnpDevice -PresentOnly | Where-Object {
    $_.Class -eq "Ports" -or
    $_.FriendlyName -match "CP210|CH340|USB Serial|UART"
} | Format-Table Status,Class,FriendlyName -Auto
```

Example:

```text
OK   Ports   USB-SERIAL CH340 (COM3)
```

তাহলে port:

```text
COM3
```

---

# 12. Flash ESP32

Run:

```powershell
idf.py -p COM3 -b 115200 flash
```

যদি error আসে:

```text
Wrong boot mode detected
```

ESP32-কে manual Download Mode-এ নাও।

### Download Mode

1. BOOT button ধরে রাখো
2. EN / RST button একবার press এবং release করো
3. 1–2 second পরে BOOT release করো
4. Flash command আবার চালাও

### Alternative

BOOT ধরে USB connect করেও download mode-এ নেওয়া যায়।

---

# 13. Monitor CSI Output

Flash complete হলে:

```powershell
idf.py -p COM3 -b 115200 monitor
```

ESP32 reset button press করলে startup log দেখা যাবে।

Successful হলে output-এর মধ্যে:

```text
CSI_DATA,...
CSI_DATA,...
CSI_DATA,...
```

দেখা যাবে।

Monitor থেকে বের হতে:

```text
Ctrl + ]
```

---

# 14. How Router-Based CSI Works

ESP32 Router-এর সাথে WiFi client হিসেবে connect করে।

তারপর ESP32 router/gateway-কে repeated ICMP Ping Request পাঠায়।

```text
ESP32  ---- Ping Request ----> Router
ESP32  <---- Ping Reply ------ Router
```

Router থেকে reply packet receive করার সময় ESP32 WiFi hardware channel response estimate করে।

এটাই CSI।

Human body signal path-এর মধ্যে থাকলে reflection / multipath change হয়।

```text
Empty Room
Router ---------------- ESP32

Person Present
Router ------ Person ---- ESP32
```

এই পরিবর্তন CSI amplitude এবং phase-এ variation তৈরি করতে পারে।

---

# 15. Data Collection Strategy

আমাদের recommended experiment:

```text
Empty Room
60 sec × multiple trials

Person 1
60 sec × multiple trials

Person 2
60 sec × multiple trials
```

Better dataset structure:

```text
dataset/
├── empty/
│   ├── empty_trial_01.csv
│   ├── empty_trial_02.csv
│   └── ...
│
├── person1/
│   ├── person1_trial_01.csv
│   └── ...
│
└── person2/
    ├── person2_trial_01.csv
    └── ...
```

---

# 16. Install Python Packages

PowerShell:

```powershell
py -m pip install pyserial pandas numpy matplotlib
```

---

# 17. Create `collect_csi.py`

Project folder-এ `collect_csi.py` file তৈরি করো।

```python
import serial
import csv
import ast
import time
from pathlib import Path

PORT = "COM3"
BAUD_RATE = 115200
DURATION = 60

CSI_COLUMNS = [
    "type", "id", "mac", "rssi", "rate", "sig_mode", "mcs",
    "bandwidth", "smoothing", "not_sounding", "aggregation",
    "stbc", "fec_coding", "sgi", "noise_floor", "ampdu_cnt",
    "channel", "secondary_channel", "local_timestamp", "ant",
    "sig_len", "rx_format", "len", "first_word", "data"
]


def parse_csi(line):
    if not line.startswith("CSI_DATA,"):
        return None

    try:
        row = next(csv.reader([line]))

        if len(row) != len(CSI_COLUMNS):
            return None

        data = dict(zip(CSI_COLUMNS, row))

        return {
            "id": int(data["id"]),
            "mac": data["mac"],
            "rssi": int(data["rssi"]),
            "channel": int(data["channel"]),
            "local_timestamp": int(data["local_timestamp"]),
            "csi_len": int(data["len"]),
            "first_word": int(data["first_word"]),
            "csi_data": ast.literal_eval(data["data"])
        }

    except Exception:
        return None


def collect(label, trial):
    folder = Path("dataset") / label
    folder.mkdir(parents=True, exist_ok=True)

    filename = folder / f"{label}_trial_{trial:02d}.csv"

    print()
    print(f"Label    : {label}")
    print(f"Trial    : {trial}")
    print(f"Duration : {DURATION} seconds")
    print(f"Output   : {filename}")
    print()

    input("Press ENTER to start recording...")

    rows = []

    with serial.Serial(PORT, BAUD_RATE, timeout=1) as ser:
        time.sleep(1)

        start_time = time.time()

        while time.time() - start_time < DURATION:
            raw = ser.readline()

            if not raw:
                continue

            line = raw.decode("utf-8", errors="ignore").strip()
            record = parse_csi(line)

            if record is None:
                continue

            elapsed = time.time() - start_time

            rows.append({
                "label": label,
                "trial": trial,
                "elapsed_time": elapsed,
                "packet_id": record["id"],
                "mac": record["mac"],
                "rssi": record["rssi"],
                "channel": record["channel"],
                "local_timestamp": record["local_timestamp"],
                "csi_len": record["csi_len"],
                "first_word": record["first_word"],
                "csi_data": str(record["csi_data"])
            })

            print(
                f"\rTime: {elapsed:5.1f}s | Packets: {len(rows)}",
                end=""
            )

    with open(filename, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "label",
                "trial",
                "elapsed_time",
                "packet_id",
                "mac",
                "rssi",
                "channel",
                "local_timestamp",
                "csi_len",
                "first_word",
                "csi_data"
            ]
        )

        writer.writeheader()
        writer.writerows(rows)

    print()
    print()
    print("Recording complete.")
    print(f"Packets saved: {len(rows)}")
    print(f"File: {filename}")


label = input("Enter label (empty/person1/person2/etc): ").strip()

trial = 1

while True:
    collect(label, trial)

    print()
    choice = input(
        "Press ENTER for another trial, or type q to quit: "
    ).strip().lower()

    if choice == "q":
        print("Data collection stopped.")
        break

    trial += 1
```

---

# 18. Important: Stop ESP-IDF Monitor Before Python Collection

Python script চালানোর আগে:

```text
Ctrl + ]
```

দিয়ে `idf.py monitor` বন্ধ করো।

কারণ একই সময়ে:

```text
idf.py monitor
```

এবং:

```text
collect_csi.py
```

দুটোই COM3 ব্যবহার করতে পারবে না।

---

# 19. Run Data Collection

Run:

```powershell
py collect_csi.py
```

Script জিজ্ঞেস করবে:

```text
Enter label (empty/person1/person2/etc):
```

### Example — Empty

```text
empty
```

তারপর:

```text
Press ENTER to start recording...
```

60 seconds পরে file:

```text
dataset\empty\empty_trial_01.csv
```

Script জিজ্ঞেস করবে:

```text
Press ENTER for another trial, or type q to quit:
```

আরেক trial চাইলে:

```text
ENTER
```

Quit করতে:

```text
q
```

---

# 20. Example Experiment

## Empty Room

Run:

```powershell
py collect_csi.py
```

Label:

```text
empty
```

Collect:

```text
empty_trial_01.csv
empty_trial_02.csv
empty_trial_03.csv
empty_trial_04.csv
empty_trial_05.csv
```

---

## Person 1

Run again:

```powershell
py collect_csi.py
```

Label:

```text
person1
```

Files:

```text
person1_trial_01.csv
person1_trial_02.csv
...
```

---

## Person 2

Label:

```text
person2
```

Files:

```text
person2_trial_01.csv
person2_trial_02.csv
...
```

---

# 21. Recommended Labels

For simple testing:

```text
empty
person1
person2
person3
```

For proper ML dataset later, better structure হতে পারে:

```text
condition = empty / present
participant = none / person1 / person2
activity = none / standing / walking / sitting
```

### Example

```text
condition   participant   activity
empty       none          none
present     person1       walking
present     person2       sitting
```

এটা পরে ML model train করার সময় বেশি useful হবে।

---

# 22. Basic Visualization Example

Python:

```python
import pandas as pd
import ast
import numpy as np
import matplotlib.pyplot as plt

df = pd.read_csv("dataset/empty/empty_trial_01.csv")

csi = df["csi_data"].apply(ast.literal_eval)

sample = np.array(csi.iloc[0])

imag = sample[0::2]
real = sample[1::2]

amplitude = np.sqrt(real**2 + imag**2)

plt.plot(amplitude)
plt.xlabel("CSI Index")
plt.ylabel("Amplitude")
plt.title("CSI Amplitude")
plt.show()
```

### Example

এতে একটি CSI packet-এর amplitude profile দেখা যাবে।

---

# 23. Experiment Rules

Dataset reliable রাখতে:

- Router একই জায়গায় রাখো
- ESP32 একই জায়গায় রাখো
- Router / ESP32 move করো না
- একই room setup রাখো
- Furniture একই রাখো
- Recording-এর আগে কয়েক second wait করো
- Empty experiment-এ room-এ কেউ থাকবে না
- Person experiment-এ clearly defined position/activity রাখো
- Multiple trials collect করো

### Example

```text
Router     3 meter sensing area      ESP32

[Router] --------------------------- [ESP32]
```

এই placement সব trial-এ একই রাখা উচিত।

---

# 24. Common Errors and Solutions

## `idf.py` not recognized

ESP-IDF environment activate করো:

```powershell
cd D:\esp\v5.5\esp-idf
.\export.ps1
```

---

## Wrong Python Environment

যদি v6.1 environment active থাকে:

নতুন PowerShell open করো এবং:

```powershell
cd D:\esp\v5.5\esp-idf
.\install.ps1 esp32
.\export.ps1
```

---

## `micro-ecc/uECC.c` missing

Run:

```powershell
cd D:\esp\v5.5\esp-idf
git submodule sync --recursive
git submodule update --init --recursive
```

---

## COM Port Not Found

Run:

```powershell
Get-PnpDevice -PresentOnly | Where-Object {
    $_.Class -eq "Ports" -or
    $_.FriendlyName -match "CP210|CH340|USB Serial|UART"
}
```

---

## Wrong Boot Mode

BOOT ধরে EN/RST press করে download mode-এ যাও।

---

## Serial Output is Garbage

Check baud:

```powershell
Select-String -Path .\sdkconfig -Pattern "CONFIG_ESP_CONSOLE_UART_BAUDRATE"
```

আমাদের working baud:

```text
115200
```

---

## Python Says COM Port Busy

`idf.py monitor`, Arduino Serial Monitor বা অন্য serial program বন্ধ করো।

---

# 25. Current Working Setup

```text
Router        : TP-Link 2.4 GHz
Receiver      : ESP32-WROOM-32
USB Serial    : CH340
ESP-IDF       : v5.5
ESP-CSI       : csi_recv_router
COM Port      : COM3
Serial Baud   : 115200
Collection    : Python + PySerial
File Format   : CSV
Recording     : 60 seconds per trial
```

---

# 26. Full Workflow Summary

```text
Install ESP-IDF v5.5
        ↓
Clone ESP-CSI
        ↓
Open csi_recv_router
        ↓
Set target = esp32
        ↓
Configure Router SSID / Password
        ↓
Set baud = 115200
        ↓
Build
        ↓
Flash ESP32
        ↓
Check CSI_DATA
        ↓
Exit monitor
        ↓
Run collect_csi.py
        ↓
Enter label
        ↓
Record 60 seconds
        ↓
CSV saved
        ↓
Repeat trials
        ↓
Visualization
        ↓
Feature Extraction
        ↓
Machine Learning
```

---

# 27. Next Steps

Project-এর পরবর্তী ধাপ:

1. Reliable dataset collect করা
2. Empty বনাম person CSI compare করা
3. CSI amplitude / phase visualize করা
4. Noise filtering করা
5. Feature extraction
6. Train/test dataset তৈরি করা
7. Basic classifier train করা
8. Human presence detection evaluate করা

---

## Project One-Line Description

> **A WiFi CSI-based human presence and activity sensing system where a normal home WiFi router acts as the transmitter and an ESP32-WROOM-32 collects channel information for analysis and machine learning.**
