# ESP32 firmware specification

প্রথম নিজস্ব [board-check application](board_check/README.md) লেখা ও build করা হয়েছে। CSI transmitter/receiver-এর অংশ এখনো specification।

SDK ব্যবহারের সঙ্গে নিজস্ব implementation-এর পার্থক্য: [code policy](../docs/ORIGINAL_CODE_POLICY_BN.md)। Windows-এ SDK environment, COM port, build, flash ও troubleshooting: [upload guide](UPLOAD_GUIDE_BN.md)।

- `transmitter/`: ESP32-WROOM-32 SoftAP; fixed channel/bandwidth; connected peer-কে timed UDP probes; probe sequence ও transmit diagnostics।
- `receiver/`: associated station; CSI enabled; source/bounds validation; callback buffer copy; bounded queue; serial writer; boot/reconnect/drop counters।
- `common/`: আমাদের record version, shared constants, metadata ও transport definitions।
- `board_check/`: boot, serial, MAC, flash ও heap diagnostics; দুই board-এ একই application দিয়ে প্রথম bring-up।

নির্বাচিত SDK **ESP-IDF v6.1**, target `esp32`; original board-check application-এর build সফল। v5.5 ছিল প্রাথমিক planning candidate; user-এর activated v6.1 setup দিয়ে build যাচাই হওয়ার পরে v6.1 নির্ধারণ করা হয়েছে। Generic ESP32-WROOM-32 DevKit ধরে specification; actual COM ports এবং board revision flash/runtime পরীক্ষায় মাপতে হবে।

CSI layout first candidate LLTF-only। ESP32-এর reported bin count, valid bins এবং model feature count আলাদা ধারণা। Packet metadata দিয়ে [data contract](../docs/DATA_CONTRACT.md) অনুসারে profile নির্ধারণ করতে হবে।

Firmware checklist: timer deadlines, no power-save, source MAC metadata, copy before callback return, no blocking serial in callback, queue overflow accounting, boot identity, steady PHY/profile, no silent truncation।

এখন [board_check](board_check/README.md) build/flash করা যায়; CSI transmitter/receiver এখনো তৈরি হয়নি। [Stage 1](../docs/IMPLEMENTATION_PLAN_BN.md)-এ কাজের ক্রম আছে।
