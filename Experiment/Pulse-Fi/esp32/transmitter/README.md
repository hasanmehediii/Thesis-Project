# Original transmitter, firmware 0.2.1

ESP-IDF v6.1 / target esp32। SoftAP `PulseFi-Lab`, WPA2 test password `pulsefi-lab-32`, channel 6, bandwidth 20 MHz, protocol 11b/g/n। এক RX client। Periodic HELLO পাওয়া address-এ 12,500 us timer deadline অনুসারে UDP probe পাঠায়; nominal 80 probes/s। Peer timeout 5 s। Overdue deadlines burst করে পূরণ করে না; skipped deadlines ও send errors report করে।

0.2.1 fixes a startup abort: ESP32/IDF accepts b/g/n together, while the earlier g/n-only bitmap returned `ESP_ERR_INVALID_ARG`. Both TX and RX must be reflashed; successful transfer of 0.2.0 did not establish successful Wi-Fi startup. [API contract](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32/api-reference/network/esp_wifi.html#_CPPv421esp_wifi_set_protocol16wifi_interface_t7uint8_t)।

Console 115200। `BOOT_V1` AP MAC দেখায়; `TX_V1` counters দেখায়। First live 60 s bench-এ RX-side UDP rate 80.00 Hz পাওয়া গেছে। এটি একটি transport run-এর evidence; every-packet delivery বা physiological accuracy-এর নিশ্চয়তা নয়।

`skipped_deadlines` counter task-এর জমে থাকা timer notifications coalesce করার সংখ্যা; timer-dispatch-এর সব missed period মাপে না। Actual rate RX timestamps ও counters থেকে যাচাই করতে হবে।

Flash/experiment instructions: [দুই-board run guide](../../docs/RUN_EXPERIMENT_BN.md)। Configuration দুই project-এর shared [header](../common/pulsefi_config.h)-এ। Header পরিবর্তন করলে TX/RX দুটো rebuild/reflash করতে হবে।
