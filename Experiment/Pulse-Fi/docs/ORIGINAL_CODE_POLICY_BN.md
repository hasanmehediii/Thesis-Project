# নিজস্ব implementation এবং SDK-এর ভূমিকা

এই project-এর প্রস্তাবিত সীমা: **নিজেদের research application নিজেরা লিখব; ESP32 hardware চালানোর জন্য official SDK ব্যবহার করব।** এটি technical recommendation; supervisor যদি কোনো আলাদা restriction দেন, সেটি অনুযায়ী scope বদলাতে হবে।

নিজস্ব transmitter/receiver firmware এবং host collector লেখা হয়েছে। ESP-IDF framework হিসেবে ব্যবহৃত; কোনো ESP-CSI example application আমাদের project firmware হিসেবে নেওয়া হয়নি। Standard API signatures/build syntax এবং vendor libraries dependencies হিসেবে ব্যবহৃত।

## কোন অংশ আমরা লিখব?

| অংশ | আমাদের কাজ |
|---|---|
| Transmitter | Network setup, probe scheduling, packet payload ও diagnostics |
| Receiver | CSI configuration, metadata capture, queue, serial protocol ও drop accounting |
| Collection | Serial parser, timestamp/session handling, CSV writer ও quality audit |
| Signal processing | নিজস্ব pipeline, validity masks, timing rules, filters-এর parameter/application choices ও window builder |
| Learning | Model definition, dataset construction, training loop ও evaluation protocol |
| Experiments | নিজস্ব data, independent splits, baselines, ablations ও result analysis |

Official API signature বা required build syntax ব্যবহারের সঙ্গে অন্য project-এর application code কপি করা এক বিষয় নয়। Existing repository/tutorial-এর transmitter, receiver, parser, preprocessing script বা trained weights আমরা import করব না।

## ESP-IDF কী দেবে?

ESP-IDF হলো Espressif-এর official SDK: chip initialization, Wi-Fi driver/API, FreeRTOS, networking stack এবং build/flash tooling দেয়। CSI-এর official entry points হলো `esp_wifi_set_csi_config()`, `esp_wifi_set_csi_rx_cb()` ও `esp_wifi_set_csi()`। আমাদের লেখা code এগুলো configure ও call করবে। [Official SDK overview](https://developer.espressif.com/esp-idf/), [Wi-Fi API](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html)।

SDK বাদ দিয়ে boot/runtime, interrupts, memory handling, Wi-Fi control ও CSI access নতুন করে তৈরি করলে কাজের বড় অংশ low-level platform development-এ চলে যাবে। আমাদের প্রশ্ন হলো CSI থেকে heart rate কতটা নির্ভরযোগ্যভাবে অনুমান করা যায়; সেই প্রশ্নের জন্য SDK-level control যথেষ্ট কি না experiment দিয়ে যাচাই করব।

Arduino-ESP32-ও ESP-IDF-এর ওপর তৈরি। তাই `.ino` ব্যবহার করলেই vendor SDK dependency চলে যায় না। Direct ESP-IDF বেছে নেওয়ার কারণ আমাদের দরকারি CSI configuration, timing, queues ও metadata সরাসরি নিয়ন্ত্রণ করা। [Arduino-ESP32 FAQ](https://docs.espressif.com/projects/arduino-esp32/en/latest/faq.html)।

## Filters এবং LSTM-ও কি সম্পূর্ণ নতুন করে লিখব?

আমাদের scientific contribution এবং implementation provenance আলাদা করে লিখব। Filter/window/normalization-এর mathematics ব্যাখ্যা করতে হবে; numerical library দিয়ে সেগুলো প্রয়োগ করলে dependency লিখতে হবে। Learning-এর জন্য ছোট reference implementation নিজেরা লিখে যাচাই করা যায়; main experiment-এর জন্য tested numerical/autograd primitives ব্যবহার করা যুক্তিযুক্ত।

একইভাবে LSTM architecture আমাদের code-এ সংজ্ঞায়িত করলেও framework-এর tensor operations ও gradients আমাদের নিজের invention নয়। Standard Butterworth বা LSTM নতুন algorithm হিসেবে দাবি করব না। শুধু code কপি না করা research novelty প্রমাণ করে না; research question, controlled comparisons ও independent evaluation দিয়ে contribution দেখাতে হবে।

Thesis-এ উপযুক্ত বক্তব্য হতে পারে:

> We developed an original application-level implementation of a CSI-based heart-rate sensing pipeline using the official ESP-IDF SDK and documented scientific-computing dependencies. The signal-processing and model design were informed by the Pulse-Fi publications.

SDK/library versions, configuration, নিজের code revision, paper-derived choices এবং আমাদের পরিবর্তন report-এ থাকবে। Supervisor-এর declaration format থাকলে তার সঙ্গে মিলিয়ে ভাষা ঠিক করতে হবে।
