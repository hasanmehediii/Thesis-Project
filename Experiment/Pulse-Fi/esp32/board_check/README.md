# Board check: প্রথম নিজস্ব firmware

এই ছোট application আমাদের লেখা। ESP-IDF system APIs দিয়ে chip information, STA/AP MAC addresses, detected flash size এবং প্রতি সেকেন্ডে uptime/heap দেখায়। কোনো GPIO pin wiring বা reference sensor প্রয়োজন নেই। এই ধাপে Wi-Fi/CSI চালু হয় না।

Target **ESP32-WROOM-32**, SDK **ESP-IDF v6.1**, serial **115200 baud**, flash configuration **4 MB / DIO / 40 MHz**। দুই board-এই একই firmware দিয়ে প্রথম পরীক্ষা করা যাবে। Board-এর আগের application flash করলে বদলে যাবে।

**Validation:** ২৪ অক্টোবর ২০২৬-এ target configuration এবং application/bootloader/partition build সফল। Application binary 130,224 bytes; partition-size check pass। Hardware flash/runtime এখনো পরীক্ষা করা হয়নি।

প্রথমে data USB cable দিয়ে **একটি board** লাগান। Device Manager -> Ports (COM & LPT)-এ port দেখুন। নিচের `COM5` উদাহরণ; নিজের port বসান। ESP-IDF environment সক্রিয় থাকা terminal-এ:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi\esp32\board_check'
idf.py set-target esp32
idf.py build
idf.py -p COM5 -b 115200 flash
idf.py -p COM5 monitor --monitor-baud 115200
```

`set-target` প্রথমবারের configuration-এর জন্য। Monitor থেকে বের হতে **Ctrl + ]**। পরে একই build দ্বিতীয় board-এর actual port দিয়ে flash করুন; দুই board-এর MAC addresses note করে TX/RX label দিন।

Representative application output; numbers/addresses hardware অনুযায়ী বদলাবে:

```text
BOARD_CHECK_V1 application=pulse_fi_board_check version=0.1.0
BOARD_CHECK_V1 target=esp32 sdk=... cores=2 chip_model_id=... chip_revision=... reset_reason_id=...
BOARD_CHECK_V1 wifi_sta_mac=...
BOARD_CHECK_V1 wifi_ap_mac=...
BOARD_CHECK_V1 detected_flash_bytes=4194304
BOARD_CHECK_V1 console_baud=115200 wifi_started=false csi_enabled=false
BOARD_CHECK_V1 sequence=0 uptime_ms=... free_heap_bytes=... minimum_free_heap_bytes=...
BOARD_CHECK_V1 sequence=1 uptime_ms=... free_heap_bytes=... minimum_free_heap_bytes=...
```

Pass condition: দুই board-এ readable application output, আলাদা MAC addresses, incrementing sequence/uptime এবং স্বাভাবিক অবস্থায় repeated reboot/panic নেই। Flash query error থাকলে তার output note করতে হবে। এটি serial/boot bring-up; CSI signal quality, heartbeat sensing বা sustained Wi-Fi stability-এর পরীক্ষা নয়।

Connecting-এ আটকে গেলে বা port busy হলে [upload troubleshooting](../UPLOAD_GUIDE_BN.md) দেখুন।
