# ESP32 firmware specification

Current firmware 0.4.0: [Pulse-Fi fixes, paired upgrade and bench validation](../docs/FIRMWARE_0_4_0.md).

নিজস্ব board-check, [transmitter](transmitter/README.md) এবং [receiver](receiver/README.md) ESP-IDF v6.1 দিয়ে build হয়েছে। প্রথম live 60 s acquisition bench pass: 4,795 CSI records, malformed/queue drops 0। এটি transport verification; physiological validation বাকি। [Experiment run guide](../docs/RUN_EXPERIMENT_BN.md) দিয়ে controlled recordings নিন।

SDK ব্যবহারের সঙ্গে নিজস্ব implementation-এর পার্থক্য: [code policy](../docs/ORIGINAL_CODE_POLICY_BN.md)। Windows-এ SDK environment, COM port, build, flash ও troubleshooting: [upload guide](UPLOAD_GUIDE_BN.md)।

- `transmitter/`: ESP32-WROOM-32 SoftAP; fixed channel/bandwidth; connected peer-কে timed UDP probes; probe sequence ও transmit diagnostics।
- `receiver/`: associated station; CSI enabled; source/bounds validation; callback buffer copy; bounded queue; serial writer; boot/reconnect/drop counters।
- `common/`: আমাদের record version, shared constants, metadata ও transport definitions।
- `board_check/`: boot, serial, MAC, flash ও heap diagnostics; দুই board-এ একই application দিয়ে প্রথম bring-up।

নির্বাচিত SDK **ESP-IDF v6.1**, target `esp32`; তিন firmware-এর build সফল। TX console 115200, RX console 921600। Shared header-এ SSID/channel/UDP settings। Actual COM ports এখন নতুন করে শনাক্ত করতে হবে; পুরোনো COM3 ধরে নেওয়া যাবে না।

CSI layout first candidate LLTF-only। ESP32-এর reported bin count, valid bins এবং model feature count আলাদা ধারণা। Packet metadata দিয়ে [data contract](../docs/DATA_CONTRACT.md) অনুসারে profile নির্ধারণ করতে হবে।

Firmware checklist: timer deadlines, no power-save, source MAC metadata, copy before callback return, no blocking serial in callback, queue overflow accounting, boot identity, steady PHY/profile, no silent truncation।

প্রথমে TX/RX flash করে 60 s bench capture-এর counters/layout/timing পরীক্ষা করুন। Filter বা model-এর মাধ্যমে hardware problem ঢাকার চেষ্টা করবেন না। [Roadmap](../docs/IMPLEMENTATION_PLAN_BN.md)-এ পরবর্তী কাজ আছে।
