# Original receiver, firmware 0.2.1

0.2.1 corrects the Wi-Fi protocol bitmap to supported 11b/g/n using the shared configuration header. The previous g/n-only bitmap caused a startup abort, confirmed in the user's RX log. Both TX and RX need the fix. A subsequent 60 s live capture produced 4,795 valid CSI records without queue/sequence gaps; this is acquisition evidence, not physiological validation.

ESP-IDF v6.1 / target esp32। Shared lab SSID-তে station হিসেবে যুক্ত হয়। Associated BSSID-এর CSI গ্রহণ করে; callback entry-তে 64-bit monotonic time নেয়, raw driver timestamp (32 bit) এবং bytes queue-তে copy করে। Callback-এ serial formatting/filtering নেই। Queue 64 records; maximum CSI 256 bytes, larger/zero/odd lengths rejected/counted।

LLTF-only; adjacent-subcarrier smoothing ও LTF merging disabled, scale automatic, ACK dump disabled। Layout এখনও hardware-এ verify করা বাকি। `first_word_invalid` raw flag অপরিবর্তিত। Radio/AGC changes-ও amplitude-এ থাকতে পারে।

Raw MCS field শুধু HT frames (`sig_mode=1`)-এ meaningful; legacy frame-এর raw bits-কে MCS estimate ধরবেন না।

Console **921600 baud**। Serial writer hex-encoded bytes পাঠায়; laptop parser সেগুলো signed int8 JSON list হিসেবে CSV-তে রাখে। `frame_type` header থাকলে 0 management/1 control/2 data/3 reserved; header না থাকলে -1। সব AP-source records থাকে, UDP packet-এর সঙ্গে এক-to-one association দাবি নেই।

`STATS_V1` cumulative counters-এ source rejects, eligible, invalid-length rejects (`oversized`), queue drops, writer count, received UDP probes ও reconnects থাকবে। Snapshot atomic counters আলাদাভাবে পড়া হয়; একেবারে একই instant-এর transaction নয়। BOOT metadata capture শুরু হওয়ার আগে emit হয়ে গেলে collector সেটি নাও পেতে পারে; raw rows-এর boot ID থাকবেই।

Build এবং প্রথম 60 s transport bench pass। Full bin mapping/masks, controlled geometry এবং physiological performance এখনও verify করা বাকি। [Run guide](../../docs/RUN_EXPERIMENT_BN.md) অনুসারে পরবর্তী controlled recording নিন।
