# Two ESP32-WROOM boards: first CSI experiment

এই code তোমার experiment-এর প্রথম ধাপ: TX Wi-Fi packet পাঠাবে, RX সেই packet-এর **CSI** USB serial-এ দেখাবে। Router, internet connection বা দুই board-এর মধ্যে wire লাগবে না। দুটো board USB দিয়ে power দাও। এটি এখনই `HUMAN/EMPTY` prediction করবে না; তার জন্য পরে labelled dataset এবং trained model লাগবে।

## 1. Supported setup

- Two **classic ESP32-WROOM-32** development boards; ESP-IDF target `esp32`.
- Code written against **ESP-IDF v5.4.2** APIs. Use that version for this first experiment. This is an ESP-IDF C project, not an Arduino `.ino` sketch.
- ESP-NOW broadcast, channel 6, HT20, MCS0 long guard interval.
- Nominal 50 packets/second (one every 20 ms); actual received rate must be measured.
- Serial output: **460800 baud** on both boards.
- Receiver collects LLTF only, normally 128 signed bytes per row. Keeping one training field makes the first dataset easier to handle.

Code has not been compiled or tested on physical boards in this workspace: ESP-IDF was not available in the terminal. Complete the checks below before recording thesis data. Other ESP32 families and IDF versions have not been validated.

## 2. Install and open ESP-IDF

Follow [Espressif's Windows setup guide for v5.4.2](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32/get-started/windows-setup.html). Install the ESP32 tools and open the **ESP-IDF PowerShell** terminal supplied by the installer.

```powershell
idf.py --version
```

Check that it reports v5.4.2. A normal VS Code terminal may not have `idf.py` available until the ESP-IDF environment is activated.

Windows Device Manager → Ports (COM & LPT) থেকে board-এর COM port দেখো। একবারে একটা board connect করে TX/RX port identify করা সহজ। নিচের COM5 এবং COM6 শুধু example; নিজের port বসাবে।

## 3. Flash transmitter (board #1)

Run from ESP-IDF PowerShell:

```powershell
cd D:\Human-Detection-with-WiFi\Experiment\esp32\transmitter
idf.py set-target esp32
idf.py build
idf.py -p COM5 flash monitor
```

Expected application messages include:

```text
Channel 6, interval 20 ms, MAC 02:43:53:49:00:01
submitted=250, errors=0
```

`submitted` means the local driver accepted the packets, not that RX received them. Exit the monitor with **Ctrl+]**. Keep TX powered; it continues sending without the monitor.

## 4. Flash receiver (board #2)

```powershell
cd D:\Human-Detection-with-WiFi\Experiment\esp32\receiver
idf.py set-target esp32
idf.py build
idf.py -p COM6 flash monitor
```

Keep both boards powered. RX should print a header and lines beginning with `CSI,`:

```text
type,rx_id,time_us,rssi,channel,len,first_word_invalid,dropped,csi
```

The last CSV field is a quoted array of signed integers. Boot messages and diagnostic logs are not CSV data; later parsers should select only lines beginning with `CSI,`.

| Field | Meaning |
|---|---|
| `rx_id` | Receiver CSI callback counter for the configured TX; **not** TX's payload sequence |
| `time_us` | Receiver time in microseconds since boot, captured in callback; not wall-clock time |
| `rssi` | Received signal strength in dBm |
| `channel` | Configured channel, initially 6 |
| `len` | Number of signed CSI bytes, normally 128 with this configuration |
| `first_word_invalid` | If 1, the first four CSI bytes are invalid |
| `dropped` | Cumulative receiver queue overflow / invalid-length drops before this row; excludes over-the-air losses |
| `csi` | Raw bytes in imaginary, real pairs |

## 5. First recording

1. Place TX and RX about 2 metres apart at fixed heights.
2. Confirm CSI lines keep arriving and `dropped` stays at zero.
3. Close the RX monitor with **Ctrl+]** before opening its port in Python.
4. In the serial logger in [the experiment guide](../README.md#16-phase-8--serial-data-save-করা), change `PORT` to RX's port and **`BAUD = 460800`**. Its original 115200 setting does not match this firmware.
5. Create the output directory before running that logger. Use a new filename for every recording: the example logger opens files in write mode and can overwrite an existing recording.
6. Record 60 seconds with the room empty, then a separate 60 seconds while walking between the boards. Keep the boards and furniture fixed.

The original logger prefixes each raw line with a laptop timestamp. Account for that extra column when parsing; the firmware header above describes the original serial line only.

At nominal 50 Hz, expect roughly 3,000 rows per minute, not the 6,000 implied by a 100 Hz setup. Measure the actual rate using `time_us` and build time-based windows. Record board model, IDF version, channel, firmware settings, placement and label with each session.

## 6. Understanding the CSI array

For classic ESP32, each complex value is stored as **imaginary byte, real byte**. Preserve the raw data. For an amplitude preview of one parsed row:

```python
import json
import numpy as np

# row is a CSV dictionary for one firmware data line.
raw = np.asarray(json.loads(row["csi"]), dtype=np.float32)
assert len(raw) == int(row["len"]) and len(raw) % 2 == 0
amplitude = np.hypot(raw[1::2], raw[0::2])
if int(row["first_word_invalid"]):
    amplitude[:2] = np.nan  # Preserve subcarrier positions across rows.
```

Not all 64 entries are usable data subcarriers; there are DC/guard entries. Use the LLTF/HT20 mapping in [Espressif's CSI documentation](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32/api-guides/wifi.html#wi-fi-channel-state-information) before selecting features. Do not treat raw phase as calibrated phase. Walking and still-person detection are different experiments; these packets alone do not establish detection accuracy.

## 7. Troubleshooting and changes

| Symptom | Check |
|---|---|
| `idf.py` not recognized | Open the installed ESP-IDF PowerShell environment |
| Flash cannot connect | Check COM port and data-capable USB cable; hold BOOT while connecting if the board requires it |
| Serial text is unreadable | Set monitor/logger to 460800; ROM boot text may briefly use 115200 |
| RX reports no CSI | Check TX is running, both builds use the same channel and TX MAC, and the boards are initially 1–2 m apart |
| CSI API reports unsupported | Confirm `CONFIG_ESP_WIFI_CSI_ENABLED=y` in receiver `sdkconfig`, then rebuild |
| `dropped` increases | Confirm baud rate; increase `EXP_INTERVAL_MS` to 40 and rebuild both boards to reduce load |
| COM port is busy | Close any other monitor or Python process using that port |

Shared settings are in [common/experiment.h](common/experiment.h). To try a different channel, use a locally permitted channel (for example 1, 6 or 11) and flash both boards after changing it. The fixed locally administered TX MAC avoids manual pairing; use a different matching MAC per pair if running multiple experiments nearby. Do not change settings halfway through a dataset without recording the change.

`sdkconfig.defaults` supplies initial defaults. If you already generated a `sdkconfig`, adjust existing values with `idf.py menuconfig`; editing defaults alone may not replace them. The receiver's CSI option is under Component config → Wi-Fi, and console baud rate is under Component config → ESP System Settings.

## Files and implementation references

- [Transmitter source](transmitter/main/main.c): sends ESP-NOW broadcasts at a fixed nominal interval.
- [Receiver source](receiver/main/main.c): filters by TX MAC, copies CSI into a bounded queue, and writes CSV from a separate task.
- [Shared configuration](common/experiment.h): initializes Wi-Fi and sets channel/bandwidth.
- [ESP-IDF v5.4.2 ESP-NOW API](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32/api-reference/network/esp_now.html).
- [Espressif ESP-CSI examples](https://github.com/espressif/esp-csi/tree/master/examples/get-started): reference for the router-free experiment approach. Those upstream examples evolve independently; this folder is self-contained and does not require cloning ESP-CSI.
