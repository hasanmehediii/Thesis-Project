# Windows থেকে ESP32-তে firmware upload

**বর্তমান অবস্থা:** নিজস্ব board-check, transmitter এবং receiver firmware build হয়েছে। First live 60 s CSI acquisition bench pass; controlled heart-rate experiment এখনো বাকি। দুই-board experiment-এর জন্য [run guide](../docs/RUN_EXPERIMENT_BN.md) অনুসরণ করুন।

এই guide USB connector এবং USB-to-UART bridge-সহ ESP32-WROOM-32 development board ধরে লেখা। শুধু bare WROOM module হলে আলাদা programming/power wiring লাগবে।

## ১. SDK environment মিলিয়ে নিন

এই project-এর নির্বাচিত SDK **v6.1**: registered EIM/user terminal এবং তিন firmware build-এর সঙ্গে মেলে। v5.5 ছিল প্রাথমিক planning candidate; এখন তার environment activate করার প্রয়োজন নেই।

এই machine-এর বর্তমান PowerShell-এ `idf.py` not recognized হলে registered v6.1 activation script load করুন:

```powershell
$env:PYTHONUTF8 = '1'
. 'C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1'
idf.py --version
```

শেষ output হওয়া উচিত `ESP-IDF v6.1`। প্রথম লাইনের `PYTHONUTF8` Unicode warning এড়াতে এই terminal-এর Python mode নির্ধারণ করে। Activation script SDK tools-এর PATH, Python environment এবং `idf.py` alias সেট করে; source directory বদলাতে হয় না।

শুধু যদি script execution blocked error আসে, একই terminal-এ নিচের command দিয়ে আগের block আবার চালান:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

এই policy change বর্তমান PowerShell process পর্যন্ত সীমিত। নতুন terminal খুললে environment আবার activate করতে হবে। GUI দিয়ে চাইলে ESP-IDF Installation Manager -> Manage Installations -> Open Dashboard -> v6.1 -> Open IDF Terminal। [Official v6.1 environment activation guide](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32/get-started/windows-start-project.html#activate-the-environment)।

অন্য installation/version ব্যবহার করলে:

Windows Start menu বা installed ESP-IDF tooling থেকে নির্দিষ্ট version-এর **ESP-IDF PowerShell/Command Prompt** খুলুন। তারপর:

```powershell
idf.py --version
$env:IDF_PATH
```

Version ও path একই SDK-এর হতে হবে। `idf.py` পাওয়া না গেলে ordinary terminal-এর বদলে configured ESP-IDF terminal ব্যবহার করুন। শুধু SDK checkout থাকলে compiler/Python environment প্রস্তুত আছে ধরে নেওয়া যাবে না। Setup লাগলে [official Windows installation guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/get-started/windows-setup.html) অনুসরণ করুন।

ইতিমধ্যে matching tools install করা থাকলে fresh PowerShell-এ SDK environment activate করার official script-ও ব্যবহার করা যায়:

```powershell
& 'D:\esp\v5.5\esp-idf\export.ps1'
idf.py --version
```

Export-এ error হলে আগে setup ঠিক করতে হবে। অন্য version-এর tool paths জোড়া দিয়ে error লুকাবেন না; global PowerShell policy পরিবর্তনও এই guide-এর অংশ নয়।

## ২. Board এবং COM port চিনুন

1. Data transfer পারে এমন USB cable দিয়ে প্রথম board যুক্ত করুন।
2. Windows **Device Manager -> Ports (COM & LPT)** দেখুন।
3. Board খুলে আবার লাগিয়ে কোন port এসেছে সেটি শনাক্ত করুন।
4. একইভাবে দ্বিতীয় board-এর port চিনে physical label দিন: TX এবং RX।

PowerShell-এ visible serial ports:

```powershell
[System.IO.Ports.SerialPort]::GetPortNames()
```

নিচে `COM5` এবং `COM6` শুধু উদাহরণ। নিজের observed port বসাতে হবে; reconnect করলে number বদলাতে পারে। এই agent session-এর port query-তে কোনো port পাওয়া যায়নি; আপনার Device Manager-এর observation দিয়ে মিলিয়ে নিন।

Port না এলে cable/USB port পরীক্ষা করুন। USB-UART chip অনুযায়ী CP210x, CH340 বা অন্য driver লাগতে পারে; WROOM module model দিয়ে bridge model নির্ধারণ করা যায় না। [Official serial connection guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/get-started/establish-serial-connection.html)।

## ৩. Source থেকে binary

ESP32-তে `.c` source সরাসরি upload হয় না। Compiler application, bootloader ও partition table-এর binaries বানায়; flash tool সেগুলো board-এর flash memory-তে লেখে। নিজের C source লিখলেও compiler/flash tool ব্যবহার করতে হয়।

Firmware লেখা হলে project-এর minimum shape হবে:

```text
transmitter/                   receiver/
  CMakeLists.txt                 CMakeLists.txt
  sdkconfig.defaults             sdkconfig.defaults
  main/                          main/
    CMakeLists.txt                 CMakeLists.txt
    transmitter_main.c             receiver_main.c
```

TX/RX project files এখন এই shape-এ তৈরি আছে। Fresh configuration-এ target `esp32` বেছে নেবেন।

## ৪. TX build ও flash, source তৈরি হওয়ার পরে

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi\esp32\transmitter'
Test-Path .\CMakeLists.txt
```

শেষ command `False` দিলে থামুন: project এখনো প্রস্তুত নয়। Firmware source প্রস্তুত হলে প্রথমবার:

```powershell
idf.py set-target esp32
idf.py build
idf.py -p COM5 -b 115200 flash
```

Flash সফল হলে আলাদাভাবে `idf.py -p COM5 monitor` চালান। Error থাকলে monitor খুলবেন না।

`set-target` প্রথম configuration-এর জন্য; এটি build/configuration পুনরায় তৈরি করতে পারে, তাই প্রতি ছোট code change-এ চালাবেন না। WROOM-32-এর target `esp32`; `esp32s3` বা `esp32c3` নয়।

প্রথম flashing attempt-এ 115200 upload baud দিয়ে শুরু করছি। এটি runtime CSI serial baud-এর আলাদা setting। Flash সফল হলে bootloader/application transfer ও verification success দেখাবে। `monitor` firmware configuration-এর console baud ব্যবহার করবে। [Official build/flash guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/get-started/start-project.html)।

Monitor বন্ধ করতে **Ctrl + ]**।

## ৫. RX build ও flash, source তৈরি হওয়ার পরে

TX monitor বন্ধ করে RX board ও তার port ঠিক করে নিন। Firmware source থাকলে:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi\esp32\receiver'
idf.py set-target esp32
idf.py build
idf.py -p COM6 -b 115200 flash
```

Flash সফল হলেই নিচের monitor command চালান। Flash failure-এর পরে পুরোনো application চলতে পারে; নতুন firmware-এর baud ধরে monitor চালালে gibberish দেখা যেতে পারে।

আমাদের planned CSI stream baud 921600। Firmware বাস্তবে সেই baud-এ configure করা হলে explicit monitor command:

```powershell
idf.py -p COM6 monitor --monitor-baud 921600
```

এই value firmware-এর actual serial configuration-এর সঙ্গে মিলতে হবে। Collection শুরু করার আগে **Ctrl + ]** দিয়ে monitor বন্ধ করুন; একই COM port collector ও monitor একসঙ্গে ব্যবহার করতে পারবে না। Dedicated collector-ই scientific CSV তৈরি করবে। [IDF Monitor](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/tools/idf-monitor.html)।

## ৬. Connecting-এ আটকে গেলে

Board-এ BOOT ও EN button থাকলে:

1. BOOT চেপে ধরে EN একবার press/release করুন।
2. BOOT ধরে রেখেই flash command চালান।
3. Connection/write শুরু হলে BOOT ছেড়ে দিন।
4. Flash শেষে প্রয়োজনে EN একবার চাপুন, BOOT ছেড়ে রেখে।

এটি manual download-mode procedure; board-এর auto-reset circuit থাকলে সাধারণত লাগবে না। [Official boot-mode instructions](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html#manual-bootloader)।

## ৭. সাধারণ সমস্যা

| সমস্যা | প্রথমে যা পরীক্ষা করবেন |
|---|---|
| `idf.py` not found | সঠিক SDK terminal/environment |
| `CMakeLists.txt` নেই | Firmware project তৈরি হয়েছে কি না; সঠিক directory |
| Port access denied/busy | অন্য monitor, Arduino Serial Monitor বা collector বন্ধ |
| COM port নেই | Data USB cable, bridge driver, Device Manager |
| Connecting timeout | Correct board/port, BOOT/EN sequence |
| `Wrong boot mode (0x13)` | Normal boot হয়েছে; উপরের BOOT ধরে EN reset ও flash procedure |
| Runtime text অস্পষ্ট | Firmware console baud বনাম monitor baud |
| Board reset হচ্ছে | Power/cable এবং boot/reset logs |
| Flash success কিন্তু CSI নেই | দুই firmware-এর channel/peer/network/CSI settings; upload success CSI success-এর প্রমাণ নয় |

প্রথম bring-up-এর নিজস্ব [boot/serial verification program](board_check/README.md) এখন প্রস্তুত; সেটির পরে TX/RX application। Prototype flash করার সময় board-এ আগে থাকা application বদলে যাবে। Agent কোনো board flash বা erase করেনি।
