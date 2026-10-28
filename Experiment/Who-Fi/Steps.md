# ESP32 CSI পরীক্ষা: Transmitter, Receiver ও Python Visualizer

এই নির্দেশিকায় এই ফোল্ডারের [Transmitter.ino](Transmitter.ino), [Receiver.ino](Receiver.ino) এবং [csi_visualizer.py](csi_visualizer.py) কীভাবে কাজ করে এবং কীভাবে চালাতে হয় তা বাংলায় ব্যাখ্যা করা হয়েছে। বর্ণনা ও ডিফল্ট মানগুলো বর্তমান কোড অনুযায়ী দেওয়া।

## ১. পুরো ব্যবস্থাটি কীভাবে কাজ করে?

```text
ESP32 Transmitter
  → ESP-NOW দিয়ে নিয়মিত Wi-Fi প্যাকেট পাঠায়
  → ESP32 Receiver প্যাকেট গ্রহণ করে এবং CSI সংগ্রহ করে
  → USB Serial দিয়ে কম্পিউটারে CSI_DATA লাইন পাঠায়
  → csi_visualizer.py ডেটা পড়ে গ্রাফ দেখায় ও CSV সংরক্ষণ করে
```

CSI-এর পূর্ণরূপ Channel State Information। এটি গ্রহণ করা Wi-Fi সিগন্যালের চ্যানেল-সংক্রান্ত পরিমাপ। এই কোডে Transmitter-এর পাঠানো payload-এ CSI থাকে না; Receiver-এর Wi-Fi ব্যবস্থাই সিগন্যাল গ্রহণের সময় CSI সরবরাহ করে।

এই সেটআপে রাউটারের SSID বা password দেওয়া নেই। দুই ESP32 একই Wi-Fi channel-এ ESP-NOW ব্যবহার করে যোগাযোগ করে। মানুষ নড়াচড়া করলে সিগন্যালের পথে পরিবর্তন ঘটতে পারে; এখানে সেই পরিবর্তন পর্যবেক্ষণের জন্য ডেটা সংগ্রহ ও গ্রাফ তৈরি করা হয়। বর্তমান কোডে মানুষ আছে/নেই নির্ধারণ করার মডেল বা সিদ্ধান্তের threshold নেই।

## ২. `Transmitter.ino` কীভাবে কাজ করে?

### গুরুত্বপূর্ণ সেটিংস

| সেটিং | বর্তমান মান | কাজ |
|---|---|---|
| `WIFI_CHANNEL` | `1` | Receiver-এর সঙ্গে একই channel ব্যবহার করা |
| `SEND_INTERVAL_MS` | `100` | প্রতি পাঠানোর পরে ১০০ মিলিসেকেন্ড অপেক্ষা; আনুমানিক ১০ প্যাকেট/সেকেন্ড |
| `BROADCAST_MAC` | `FF:FF:FF:FF:FF:FF` | নির্দিষ্ট Receiver MAC না লিখে broadcast করা |
| `PACKET_MAGIC` | `0x43534931` | পরীক্ষার প্যাকেট চেনার জন্য নির্দিষ্ট পরিচায়ক |
| Serial baud | `115200` | Serial Monitor-এর যোগাযোগের গতি |

### `setup()`: একবারের প্রস্তুতি

১. Serial চালু করে এবং শুরুর বার্তা দেখায়। Sketch-এ ESP32 Arduino core-এর major version ৩-এর কম হলে compile বন্ধ করার নির্দেশ আছে। ব্যবহৃত API-গুলোও ইনস্টল করা core-এ থাকতে হবে।

২. `WiFi.mode(WIFI_STA)` দিয়ে station mode চালু করে। `WiFi.disconnect()` ব্যবহার করে; কোনো router-এ সংযোগ করার কোড নেই।

৩. Wi-Fi sleep বন্ধ করে, 802.11 b/g/n protocol, HT20 bandwidth এবং channel ১ সেট করে। HT20 এখানে ২০ MHz bandwidth-এর সেটিং।

৪. `esp_now_init()` দিয়ে ESP-NOW চালু করে। Broadcast address-কে peer হিসেবে যোগ করে; `peer.encrypt = false` থাকায় এই peer-এর encryption চালু করা হয়নি।

৫. Broadcast peer-এর জন্য `WIFI_PHY_MODE_HT20` এবং `WIFI_PHY_RATE_MCS0_LGI` rate configuration দেয়। শেষে নিজের MAC এবং `TX READY` বার্তা প্রিন্ট করে।

`requireOK()` প্রতিটি সংশ্লিষ্ট API call-এর ফল দেখায়। কোনো call ব্যর্থ হলে `STOP` দেখিয়ে সেখানেই অপেক্ষা করে, পরের প্রস্তুতিতে এগোয় না।

### `loop()`: বারবার প্যাকেট পাঠানো

প্রতিবার `TxPacket` তৈরি হয়। এতে দুটি `uint32_t` field থাকে:

- `magic`: একই পরীক্ষার প্যাকেট চেনার পরিচায়ক।
- `sequence`: ক্রমবর্ধমান প্যাকেট নম্বর; প্রথম প্যাকেটে ১।

`esp_now_send()` দিয়ে প্যাকেট পাঠানোর অনুরোধ করে। সফল হলে `TX queued: 1`, `TX queued: 2` ইত্যাদি দেখায়। **`TX queued` মানে পাঠানোর জন্য গ্রহণ করা হয়েছে; Receiver প্যাকেট পেয়েছে এমন নিশ্চয়তা নয়।** গ্রহণ নিশ্চিত করতে Receiver-এর `ESP-NOW RX` ও `Last seq` দেখতে হবে।

শেষে `delay(100)` চলে। অন্যান্য কাজের সময়ও যোগ হয়, তাই ১০ প্যাকেট/সেকেন্ড একটি আনুমানিক হার।

## ৩. `Receiver.ino` কীভাবে কাজ করে?

### `setup()`: গ্রহণ ও CSI চালু করা

১. `115200` baud-এ Serial চালু করে। Core build-এ CSI-enabled macro পাওয়া গেলে `YES`, না হলে warning দেখায়। Warning-এর পরও পরবর্তী initialization চেষ্টা করা হয়।

২. `xQueueCreate(4, sizeof(CsiSample))` দিয়ে চারটি CSI sample রাখার queue তৈরি করে। Queue তৈরি না হলে থেমে যায়।

৩. Transmitter-এর মতো station mode, sleep বন্ধ, b/g/n, HT20 এবং channel ১ সেট করে।

৪. ESP-NOW চালু করে `onEspNowReceive()` callback নিবন্ধন করে এবং promiscuous mode চালু করে।

৫. CSI configuration-এ LLTF, HT-LTF, STBC HT-LTF2, LTF merge ও channel filter চালু রাখে; manual scaling বন্ধ রাখে। `onCsi()` callback নিবন্ধন করে CSI capture চালু করে।

৬. `RX READY` এবং Serial output-এর header দেখায়। এই বার্তা দেখার পরে Transmitter চালু করতে কোডে বলা হয়েছে।

এখানেও `requireOK()`-এর মাধ্যমে পরীক্ষা করা কোনো API call ব্যর্থ হলে সংশ্লিষ্ট error দেখিয়ে কাজ থামানো হয়।

### `onEspNowReceive()`: Transmitter চেনা

প্যাকেট এলে callback প্রথমে pointer, payload-এর দৈর্ঘ্য এবং `PACKET_MAGIC` পরীক্ষা করে। প্রথম মিল পাওয়া প্যাকেটের source MAC-কে `senderMac` হিসেবে মনে রাখে।

এরপর শুধু সেই MAC থেকে আসা সঠিক পরীক্ষার প্যাকেটের জন্য `espNowRx` বাড়ায় এবং `lastSequence` আপডেট করে। MAC আগে থেকে বসাতে হয় না। একাধিক একই ধরনের Transmitter চললে প্রথম গ্রহণযোগ্য sender-টিই নির্বাচিত হয়; Receiver restart না হওয়া পর্যন্ত এই কোডে sender পরিবর্তনের ব্যবস্থা নেই।

### `onCsi()`: CSI বাছাই ও queue-তে রাখা

প্রথমে খালি বা অকার্যকর buffer বাদ দেয়। এরপর:

- `csiAll` বাড়ায়; এতে অন্য Wi-Fi traffic-এর CSI callback-ও থাকতে পারে। এটি সব Wi-Fi packet-এর মোট সংখ্যা নয়।
- Sender এখনও জানা না থাকলে বা CSI-এর MAC নির্বাচিত sender-এর সঙ্গে না মিললে সেই sample বাদ দেয়।
- MAC মিললে `csiFromTx` বাড়ায়।
- আগের queue করার চেষ্টার পর ২০০ মিলিসেকেন্ড না পেরোলে sample সংরক্ষণ করে না। ফলে Serial-এর জন্য সর্বোচ্চ প্রায় ৫টি record/সেকেন্ড বাছাই করা হয়।
- সময়, MAC, RSSI, invalid flag এবং সর্বোচ্চ `384` byte raw CSI একটি `CsiSample`-এ কপি করে।
- অপেক্ষা না করে queue-তে sample দেওয়ার চেষ্টা করে। Queue পূর্ণ থাকলে `queueDrops` বাড়ায়।

Callback Wi-Fi task-এর মধ্যে চলে। সেখানে দীর্ঘ Serial print না করে queue ব্যবহার করা হয়েছে, যাতে printing-এর জন্য callback আটকে না থাকে। শুরুতে sender চেনার আগের CSI বাদ যেতে পারে।

### `loop()`: কম্পিউটারে ডেটা পাঠানো

Queue থেকে sample নিয়ে এক লাইন CSV-ধরনের output দেয়:

```text
CSI_DATA,timestamp_ms,mac,rssi,length,first_word_invalid,"[raw CSI values]"
```

| অংশ | অর্থ |
|---|---|
| `timestamp_ms` | Receiver-এর `millis()` অনুযায়ী sample নেওয়ার সময়; কম্পিউটারের ঘড়ির সময় নয় |
| `mac` | নির্বাচিত sender-এর MAC |
| `rssi` | গ্রহণ করা সিগন্যালের RSSI, dBm এককে |
| `length` | এই লাইনে পাঠানো raw CSI byte-এর সংখ্যা |
| `first_word_invalid` | `1` হলে প্রথম চার byte ব্যবহার না করার নির্দেশক |
| `data` | Signed byte-এর তালিকা; মান `-128` থেকে `127` |

প্রতি প্রায় এক সেকেন্ডে `STATUS` লাইনও আসে:

| কাউন্টার | কী বোঝায় |
|---|---|
| `ESP-NOW RX` | নির্বাচিত sender-এর গ্রহণযোগ্য পরীক্ষার প্যাকেটের মোট সংখ্যা |
| `CSI all` | প্রাথমিক buffer পরীক্ষা পেরোনো CSI callback-এর মোট সংখ্যা |
| `CSI from TX` | Sender MAC মেলা CSI sample-এর সংখ্যা; ২০০ ms সীমা প্রয়োগের আগের হিসাব |
| `Dropped` | Queue পূর্ণ হওয়ায় সংরক্ষণ করা যায়নি এমন sample-এর সংখ্যা |
| `Last seq` | সর্বশেষ গ্রহণযোগ্য প্যাকেটের sequence |

২০০ ms সীমার কারণে বাদ যাওয়া sample `Dropped`-এ যোগ হয় না। `Discovered sender MAC` বার্তাটিও প্রতি discovery-তে নিশ্চিতভাবে আসে না: status ছাপানোর সময় `espNowRx == 1` হলেই সেটি ছাপানো হয়।

## ৪. `csi_visualizer.py` কীভাবে কাজ করে?

স্ক্রিপ্টের দুটি মূল mode: Receiver-এর Serial থেকে **live** ডেটা পড়া এবং আগে সংরক্ষিত Serial text log থেকে **offline** ছবি তৈরি করা।

### `parse_csi_line()`: লাইন থেকে ব্যবহারযোগ্য sample

১. শুধু `CSI_DATA,` দিয়ে শুরু হওয়া লাইন প্রক্রিয়া করে। সাধারণ startup ও status বার্তা বাদ যায়।

২. `csv.reader` দিয়ে সাতটি field আলাদা করে। CSI array-তে comma থাকায় Receiver সেটিকে double quote-এর মধ্যে পাঠায়।

৩. `ast.literal_eval()` দিয়ে array-কে Python list-এ রূপান্তর করে; সাধারণ `eval()` ব্যবহার করে না। প্রতিটি মান integer ও নির্ধারিত সীমার মধ্যে আছে কি না এবং `length` তালিকার দৈর্ঘ্যের সঙ্গে মেলে কি না পরীক্ষা করে।

৪. `first_word_invalid` শূন্য না হলে হিসাব থেকে প্রথম চার byte বাদ দেয়। অবশিষ্ট byte বিজোড় হলে শেষ byte বাদ দেয়। অন্তত একটি জোড়া না থাকলে sample গ্রহণ করে না। মূল `raw_csi` তালিকা অক্ষত রাখে।

৫. প্রতি দুই মানকে একটি coefficient pair ধরে magnitude হিসাব করে:

```text
magnitude = sqrt(a² + b²)
উদাহরণ: একটি জোড়া [3, 4] হলে magnitude = 5
```

এই magnitude হিসাবের জন্য জোড়ার দুই অংশের ক্রম ফল পরিবর্তন করে না। স্ক্রিপ্ট phase হিসাব করে না। শূন্য নয় এমন magnitude-গুলোর গড়কে `mean_amplitude` ধরে; সব শূন্য হলে গড় ০ রাখে।

অকার্যকর record পেলে `None` ফেরত দেয়। Header-ও `CSI_DATA,` দিয়ে শুরু হলেও বৈধ sample নয়, তাই বাদ পড়ে; live mode-এ সেটি `bad_lines`-এ গণনা হতে পারে।

### তিনটি গ্রাফ কী দেখায়?

| গ্রাফ | ব্যাখ্যা |
|---|---|
| Mean magnitude | প্রতিটি sample-এর nonzero coefficient magnitude-এর গড়; একক `a.u.` বা arbitrary units |
| CSI magnitude heatmap | সময়ের সঙ্গে প্রতিটি coefficient pair-এর magnitude রঙে দেখায় |
| RSSI | সময়ের সঙ্গে গ্রহণ করা সিগন্যালের RSSI দেখায় |

Heatmap-এর উল্লম্ব অক্ষ `CSI coefficient pair index`; সরাসরি নির্দিষ্ট physical subcarrier নম্বর ধরে নেওয়া ঠিক হবে না। LLTF ও HT-LTF-এর ডেটা একসঙ্গে থাকতে পারে, আর স্ক্রিপ্ট আলাদাভাবে সেগুলো decode করে না। শূন্য magnitude heatmap-এ `NaN` হিসেবে বাদ দেওয়া হয়।

Line plot timestamp ব্যবহার করে। Heatmap-এ sample-গুলো প্রথম থেকে শেষ সময়ের মধ্যে সমান দূরত্বে বসে; sampling অনিয়মিত হলে মাঝের সময়ের ফাঁক হুবহু বোঝায় না।

### `run_live()`: Serial পড়া, গ্রাফ ও CSV

- `pyserial` দিয়ে Receiver-এর COM port খোলে। একটি background thread Serial পড়ে ও প্রতিটি বৈধ sample CSV-তে লেখে।
- `deque`-তে সাম্প্রতিক sample রাখে; default `--history 100`। Thread ও গ্রাফের মধ্যে ডেটা পড়া/লেখার জন্য lock ব্যবহার করে।
- `FuncAnimation` প্রতি `500` ms-এ গ্রাফ refresh করে। এটি Receiver-এর sample rate নয়।
- Live graph-এর সময় সাম্প্রতিক window-এর প্রথম sample থেকে গণনা হয়। সর্বোচ্চ ৫ sample/সেকেন্ড হলে ১০০ sample প্রায় ২০ সেকেন্ডের ডেটা দেখায়।
- Live heatmap-এর রঙের সীমা বর্তমান ডেটার ৫ম ও ৯৫তম percentile দিয়ে বদলায়; আলাদা window-তে একই রঙের magnitude একই নাও হতে পারে।
- প্রতি ১০টি saved sample-এ file flush করে। Graph window বন্ধ করলে reader থামায়, Serial ও file বন্ধ করে।

Default output-এর ধরন:

```text
csi_recordings/csi_empty_YYYYMMDD_HHMMSS.csv
```

এখানে `empty` ব্যবহারকারীর দেওয়া label। Filename-এর সময় কম্পিউটারের স্থানীয় সময়, আর CSV-এর `timestamp_ms` Receiver-এর সময়। Graph শুধু সাম্প্রতিক sample দেখালেও CSV-তে পুরো session-এর গ্রহণ করা বৈধ record লেখা হয়।

### `save_one()`: CSV-তে কী থাকে?

CSV columns: `timestamp_ms`, `mac`, `rssi_dbm`, `csi_len`, `first_word_invalid`, `mean_amplitude`, `label`, `amplitudes_json`, `raw_csi_json`।

`amplitudes_json`-এ হিসাব করা magnitude এবং `raw_csi_json`-এ Receiver থেকে পাওয়া মূল byte list থাকে। Mean ও magnitude চার ঘর দশমিক পর্যন্ত round করা হয়। `label` পরীক্ষার অবস্থা চিহ্নিত করে; এটি মডেলের prediction নয়।

### `run_offline()` ও `main()`

`run_offline()` UTF-8 Serial text log পড়ে সব বৈধ sample সংগ্রহ করে। `Agg` backend ব্যবহার করায় graph window খোলে না; PNG সংরক্ষণ করে। `--image` না দিলে input file-এর নামের extension বদলে `.png` করে। `--csv` দিলে CSV-ও লেখে। কোনো বৈধ sample না থাকলে error message দিয়ে থামে।

Offline CSV-তে `--label` ব্যবহার হয়, তবে বর্তমান offline graph-এর title সবসময় `unlabeled` লেখা থাকে। Live mode থেকে পাওয়া processed CSV সরাসরি `--file`-এর input নয়; এই option মূল `CSI_DATA,...` text log আশা করে।

`main()` command-line argument পড়ে। `--port`, `--file`, `--list-ports`—এই তিনটির মধ্যে ঠিক একটি বেছে নিতে হয়।

## ৫. ধাপে ধাপে চালানোর নিয়ম

### ধাপ ১: দুই ESP32-তে আলাদা sketch upload

১. Arduino IDE-তে উপযুক্ত ESP32 board/core ও port নির্বাচন করুন। দুই sketch-এই core major version অন্তত ৩ প্রয়োজন বলে check আছে; Receiver-এর জন্য CSI support-ও প্রয়োজন।
২. Arduino sketch আলাদা directory-তে রাখুন: `Transmitter/Transmitter.ino` এবং `Receiver/Receiver.ino`। এই `Code` folder-এর দুই `.ino` একসঙ্গে একটি sketch হিসেবে compile করবেন না; দুটিতেই নিজস্ব `setup()` ও `loop()` আছে।
৩. এক board-এ Transmitter, অন্য board-এ Receiver upload করুন।
৪. Receiver-এর Serial Monitor `115200` baud-এ খুলুন। `RX READY` দেখার পরে Transmitter চালু করুন। Receiver-এর `ESP-NOW RX`, `CSI from TX` ও `CSI_DATA` বাড়ছে কি না দেখুন।

### ধাপ ২: Python dependency প্রস্তুত করুন

প্রকল্পের root থেকে PowerShell-এ:

```powershell
cd D:\Human-Detection-with-WiFi\Experiment\Code
python -m pip install numpy matplotlib pyserial
```

`numpy` হিসাব করে, `matplotlib` গ্রাফ বানায়, `pyserial` Serial port ব্যবহার করে। Offline mode-এ `pyserial` লাগে না।

### ধাপ ৩: Receiver-এর COM port শনাক্ত করুন

```powershell
python csi_visualizer.py --list-ports
```

তালিকা থেকে Receiver-এর port নিন। নিচের `COM4` কেবল উদাহরণ; আপনার port বসাবেন। Python চালানোর আগে Receiver-এর Arduino Serial Monitor/Plotter বন্ধ করুন, যাতে port অন্য অ্যাপের দখলে না থাকে।

### ধাপ ৪: Live graph ও recording চালু করুন

```powershell
python csi_visualizer.py --port COM4 --label empty
```

ফাঁকা অবস্থার পরীক্ষা শেষ হলে graph window বন্ধ করুন। এরপর পরীক্ষার অবস্থা বদলে আলাদা session চালান:

```powershell
python csi_visualizer.py --port COM4 --label standing
python csi_visualizer.py --port COM4 --label walking
```

এই command-গুলো একটির session বন্ধ করার পরে পরেরটি চালাবেন। একটি session-এর সব row-এ একই label লেখা হয়; অবস্থার সঙ্গে label নিজে থেকে বদলায় না। Board-এর অবস্থান স্থির রেখে আলাদা অবস্থার recording তুলনা করুন।

নিজস্ব history ও output folder চাইলে:

```powershell
python csi_visualizer.py --port COM4 --baud 115200 --label walking --history 200 --output-dir csi_recordings
```

### ধাপ ৫: পুরোনো Serial log থেকে ছবি বানান

Serial Monitor-এর পূর্ণ `CSI_DATA` লাইনগুলো `receiver_log.txt`-তে সংরক্ষণ করুন। এরপর:

```powershell
python csi_visualizer.py --file receiver_log.txt
```

এতে `receiver_log.png` হবে। নির্দিষ্ট ছবি, CSV ও label চাইলে:

```powershell
python csi_visualizer.py --file receiver_log.txt --image walking.png --csv walking.csv --label walking
```

Offline `--image`-এর parent folder প্রয়োজন হলে কোড তৈরি করে; `--csv`-এর জন্য nested folder দিলে সেটি আগে থেকে থাকতে হবে।

## ৬. সমস্যা হলে কী দেখবেন?

| লক্ষণ | যাচাই করার বিষয় |
|---|---|
| Compile error | ESP32 board/core version ও সংশ্লিষ্ট API; দুই sketch আলাদা folder-এ আছে কি না |
| `STOP` | এর ঠিক আগের step-এর API error; সেটি সফল না হওয়া পর্যন্ত setup এগোয় না |
| `ESP-NOW RX: 0` | Transmitter চালু আছে কি না, দুই board একই channel-এ আছে কি না এবং signal পৌঁছাচ্ছে কি না |
| `CSI all` বাড়ে, `CSI from TX` বাড়ে না | অন্য traffic-এর CSI আসতে পারে; পরীক্ষার ESP-NOW packet ও sender discovery হয়েছে কি না দেখুন |
| ESP-NOW আসে কিন্তু CSI আসে না | CSI build warning ও CSI configuration/enable-এর ফল দেখুন |
| `Dropped` বাড়ে | Queue পূর্ণ হচ্ছে; sample বের করার তুলনায় queue-তে চাপ বেশি |
| Port খোলা যাচ্ছে না | সঠিক Receiver COM port, USB সংযোগ এবং অন্য অ্যাপ port ব্যবহার করছে কি না |
| `No complete CSI_DATA records...` | মূল Serial text log ব্যবহার করেছেন কি না; পূর্ণ সাতটি field ও সম্পূর্ণ array আছে কি না |
| Graph পরিবর্তন হয়, কিন্তু detection নেই | বর্তমান script শুধু visualization ও logging করে; classifier নেই |

## ৭. ফলাফল বোঝার সময় সীমাবদ্ধতা

Transmitter-এর পাঠানোর হার, Receiver-এর CSI callback-এর হার এবং Serial-এ সংরক্ষিত record-এর হার আলাদা। Python কেবল Serial-এ আসা বৈধ record পায়; Receiver যেসব sample বাদ দিয়েছে সেগুলো উদ্ধার করে না।

Receiver raw CSI সর্বোচ্চ ৩৮৪ byte কপি করে এবং কপি করা দৈর্ঘ্যই পাঠায়। মূল CSI আরও বড় হলে Python-এর length check সেই Receiver-side truncation ধরতে পারবে না। CSI output-এ packet sequence-ও নেই, তাই প্রতিটি saved sample-কে নির্দিষ্ট Transmitter sequence-এর সঙ্গে সরাসরি মেলানো যায় না।

গ্রাফের ওঠানামা একাই মানুষের উপস্থিতির নিশ্চিত প্রমাণ নয়। বর্তমান ফাইলগুলো ডেটা সংগ্রহ, অবস্থার label দেওয়া এবং পরিবর্তন দেখার ব্যবস্থা তৈরি করে। নির্ভরযোগ্য detection করতে আলাদা বিশ্লেষণ বা model এবং যাচাই করা পরীক্ষার ফল প্রয়োজন।
