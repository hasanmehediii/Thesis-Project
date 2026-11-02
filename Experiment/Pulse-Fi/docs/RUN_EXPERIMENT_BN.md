# দুই ESP32 দিয়ে প্রথম CSI experiment

**৩ নভেম্বর ২০২৬: firmware 0.4.0 প্রস্তুত।** নতুন code build হয়েছে, board-এ এখনো
upload হয়নি। দুই board একসঙ্গে update এবং quality-check bench-এর জন্য আগে
[0.4.0 upgrade guide](FIRMWARE_0_4_0.md) অনুসরণ করুন। নিচের 0.2.1 নির্দেশনা
আগের bring-up-এর ইতিহাস; V2 control exchange-এর সঙ্গে পুরোনো firmware মেশাবেন না।

**২৮ অক্টোবর ২০২৬:** First real 60 s acquisition bench pass: 4,795 records, 79.95 Hz CSI, 80.00 Hz UDP, malformed/queue drops 0। Session `20261028T145921Z_7f255f25` local `data/raw/`-এ আছে; geometry/occupancy জানা নেই। এখন এই guide অনুসারে controlled recordings নিতে হবে।

**Startup fix, firmware 0.2.1:** User-এর RX log-এ Wi-Fi protocol `11g|11n` mask reject হয়ে reboot loop দেখা গেছে। এখন shared header-এ supported `11b|11g|11n` mask আছে। TX-তেও একই পুরোনো setting ছিল, তাই **দুই board-এই 0.2.1 reflash করতে হবে**। Boot log-এর application version/`BOOT_V1`-এ `0.2.1` দেখে নিশ্চিত হবেন। Driver-supported combinations: [ESP-IDF API](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32/api-reference/network/esp_wifi.html#_CPPv421esp_wifi_set_protocol16wifi_interface_t7uint8_t)।

## ১. যা লাগবে

- দুইটি ESP32-WROOM-32 development board, data USB cables, laptop এবং board দুটিকে একসঙ্গে power দেওয়ার ব্যবস্থা।
- Board-এ কাগজ দিয়ে **TX** ও **RX** লিখে দিন। GPIO wire দিয়ে তাদের যুক্ত করতে হবে না। Internet/router লাগবে না।
- TX ও RX stable stand-এ রাখুন। প্রথমে antenna-to-antenna distance 1 m মাপুন। Antenna orientation এবং height একইভাবে note করুন।
- প্রথম board-এর boot/serial check আগের user-provided log-এ সফল হয়েছিল। দ্বিতীয়টি এখনো পরীক্ষা না করে থাকলে [board_check](../esp32/board_check/README.md) চালাতে পারেন।

## ২. ESP-IDF terminal খুলুন

PowerShell-এ:

```powershell
$env:PYTHONUTF8 = '1'
. 'C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1'
idf.py --version
```

Expected version `ESP-IDF v6.1`। Activation problem হলে [upload guide](../esp32/UPLOAD_GUIDE_BN.md) দেখুন।

## ৩. TX flash করুন

শুধু TX board laptop-এ লাগিয়ে Device Manager -> Ports (COM & LPT)-এ নাম দেখুন। Port আগের দিনের COM3 থাকবে এমন নিশ্চয়তা নেই। নিচের `Read-Host`-এ যেমন `COM3` লিখবেন, শুধু সেই observed number দিন:

```powershell
[System.IO.Ports.SerialPort]::GetPortNames()
$txPort = (Read-Host 'TX board COM port').Trim()
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi\esp32\transmitter'
idf.py build
idf.py -p $txPort -b 115200 flash
```

Flash শেষে verification success এবং `Done` দেখুন। Flash error থাকলে আগে সেটি সমাধান করুন; তখন monitor চালাবেন না। সফল flash-এর পরে আলাদাভাবে:

```powershell
idf.py -p $txPort monitor --monitor-baud 115200
```

TX output-এ `BOOT_V1` role `transmitter`, SSID `PulseFi-Lab`, এবং `TX_V1` দেখা উচিত। RX না এলে `peer_active=false` স্বাভাবিক। **Ctrl + ]** দিয়ে monitor বন্ধ করুন। TX-কে power দিন/চালু রাখুন। Flash করলে board-এর আগের application বদলাবে।

TX নিজের WPA2 network তৈরি করে; RX নিজেই connect করবে। Laptop/phone-কে `PulseFi-Lab`-এ connect করবেন না: AP-তে এক client-এর জায়গা RX-এর জন্য রাখা আছে।

## ৪. RX flash করুন

RX board laptop-এ লাগিয়ে তার port চিনুন:

```powershell
[System.IO.Ports.SerialPort]::GetPortNames()
$rxPort = (Read-Host 'RX board COM port').Trim()
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi\esp32\receiver'
idf.py build
idf.py -p $rxPort -b 115200 flash
```

Flash verification ও `Done` দেখা গেলে আলাদা command দিন:

```powershell
idf.py -p $rxPort monitor --monitor-baud 921600
```

`Wrong boot mode detected (0x13)` হলে chip normal flash-boot mode-এ আছে। Monitor বন্ধ রেখে RX-এর BOOT চেপে ধরুন, EN একবার press/release করুন, BOOT ধরে রেখেই flash command চালান। `Connected to ESP32`/writing শুরু হলে BOOT ছেড়ে দিন। সফল flash-এর পরে monitor চালান। [Official manual bootloader instructions](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html#manual-bootloader)।

RX runtime serial **921600**; flash baud **115200**। দুটো আলাদা setting। Receiver reboot হলে ROM-এর প্রথম কয়েকটি character অন্য baud-এর জন্য অস্পষ্ট হতে পারে; application-এর `BOOT_V1`, `CSI_V1` ও `STATS_V1` readable হওয়া দরকার।

দুই board power পেলে RX network-এ যুক্ত হয়ে periodic HELLO পাঠাবে; TX সেই address-এ nominal 80 UDP probes/s পাঠাবে। প্রথম connection-এর পরে প্রায় 30 s warm-up দিন। `STATS_V1`-এ `udp_received`, `eligible` ও `written` বাড়ছে কি না দেখুন; `queue_drops` ideally 0। Actual CSI count-এ beacon/retry থাকতে পারে।

**CSI lines দেখা গেলে Ctrl + ] দিয়ে monitor বন্ধ করুন। Collector চালানোর সময় অন্য serial monitor খোলা থাকবে না।** দুই board power-এ থাকবে; laptop-এর data connection RX-এর সঙ্গে লাগবে।

## ৫. প্রথম 60 s bench capture

Project-local `.venv`-এ capture/plot dependencies প্রস্তুত করা হয়েছে। Fresh checkout-এ দরকার হলে নিচের setup block ব্যবহার করুন; এতে vendor SDK Python environment বদলাবে না:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
python -m venv .venv
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install -r requirements-collection.lock.txt
```

Lock file এই machine-এর Python 3.14.4-এ যাচাই করা versions ধরে। Broad dependency ranges আলাদা `requirements-collection.txt`-এ আছে; environment বদলালে পুনরায় পরীক্ষা করতে হবে। প্রস্তুত environment থাকলে সরাসরি:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
.\.venv\Scripts\python.exe collection\capture.py --port $rxPort --duration 60 --condition bench --distance 1
```

নতুন terminal খুললে `$rxPort` আবার observed port দিয়ে set করতে হবে। Command-এ শুধু RX-এর port দেবেন। Collector-এর `CSI=...` সংখ্যা বাড়তে হবে। এটি `data/raw/<unique_session_id>/`-এ লিখবে:

- `raw.csv`: signed complex CSI bytes, device/host timestamps ও radio metadata।
- `serial.log`: receiver থেকে পাওয়া original bytes; boot/debug lines-ও থাকে।
- `session.json`: condition, distance, local source hashes ও unlabeled status।
- `device_stats.csv`, `capture_summary.json`, `malformed_lines.log`: diagnostic evidence।

প্রতিবার নতুন directory হবে; আগের raw recording overwrite হবে না। Ctrl+C দিয়েও final summary save করে বন্ধ করা যায়। Zero CSI হলে tool failure status দেবে; শুধু file তৈরি হওয়াকে successful experiment বলা যাবে না।

## ৬. Plot ও bench review

Collector যে session-directory path print করেছে সেটি নিচের prompt-এ paste করুন:

```powershell
$session = Read-Host 'Session directory path printed by collector'
.\.venv\Scripts\python.exe plotting\plot_raw.py $session
```

সেই folder-এ `raw_preview.png` হবে: raw amplitude (coefficient index 20), RSSI এবং interarrival histogram। অন্য raw coefficient দেখতে `--bin 25` ব্যবহার করা যায়। Plot সবচেয়ে বড় এক boot/layout group নেয়, available থাকলে data frames নেয়; তাই selected profile-এর interval পুরো recording-এর packet interval নয়। এক preview দিয়ে সব subcarrier-এর quality যাচাই হয়েছে বলা যাবে না।

Bench review-এ দেখব: CSI পাওয়া যাচ্ছে কি না; lengths/profiles; timestamps বাড়ছে কি না; queue drop; malformed records; বড় gaps; UDP count-এর অগ্রগতি। Summary-এর observed CSI rate **সব captured AP-source frame** ধরে, তাই 80-এর বেশি হতে পারে। Metadata validity, frame class ও timing যাচাই না করে এই rate-কে probe rate বলা যাবে না।

প্রথম bench শেষে `capture_summary.json` এবং RX-এর কয়েকটি `STATS_V1` line review করার জন্য দিন। Device-এ counters lifetime cumulative; collector-এর প্রথম sample-এর আগের events-ও শেষ counters-এ থাকতে পারে।

## ৭. Bench ঠিক হলে experimental recordings

একই placement রেখে আলাদা session নিন:

```powershell
.\.venv\Scripts\python.exe collection\capture.py --port $rxPort --duration 120 --condition empty_room --distance 1
.\.venv\Scripts\python.exe collection\capture.py --port $rxPort --duration 300 --condition seated_still --subject P01 --distance 1
.\.venv\Scripts\python.exe collection\capture.py --port $rxPort --duration 60 --condition movement --subject P01 --distance 1
```

দ্বিতীয় command চালানোর আগে একজন দুই board-এর মাঝখানে বসবেন, স্বাভাবিকভাবে শ্বাস নেবেন এবং স্থির থাকবেন। চেয়ার, antenna ও cables স্থির রাখুন। `movement` session-এ সাধারণ ছোট নড়াচড়া আলাদা condition হিসেবে থাকবে। Conditions বদলাতে commands একটির পরে আরেকটি নিজে চালান। প্রতিটি session-এ measured distances, height/orientation ও movement notes লিখুন; CLI-তে `--notes "..."` যোগ করা যায়।

এগুলো **unlabeled CSI recordings**। Raw amplitude-এর ওঠানামা heartbeat প্রমাণ করে না। Reference BPM sensor যুক্ত ও synchronized হওয়ার পরে filtering/windowing ও supervised HR training করব। এখন কোনো trained model, physiological accuracy বা real-time BPM output নেই।

## সমস্যা হলে

- `peer_active=false` / `udp_received=0`: দুই board power, সঠিক TX/RX firmware, matching SSID/channel ও association logs দেখুন।
- UDP বাড়ে কিন্তু CSI শূন্য: CSI enabled/profile/source counters এবং full RX startup log দেখুন; blind filtering দিয়ে ঢাকবেন না।
- Gibberish: RX monitor/collector 921600, TX/board-check monitor 115200।
- Port busy: অন্য monitor/collector বন্ধ করুন।
- No port: data cable, USB-UART driver এবং actual Device Manager port দেখুন।
- NVS init error: error log দিন; এই firmware নিজে থেকে NVS erase করে না।
- Flash timeout: [BOOT/EN procedure](../esp32/UPLOAD_GUIDE_BN.md) দেখুন।
