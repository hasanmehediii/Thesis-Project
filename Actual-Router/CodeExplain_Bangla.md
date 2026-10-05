# ESP32 Router CSI Receiver: কোডের বিস্তারিত বাংলা ব্যাখ্যা

এই নথিতে প্রজেক্টে ব্যবহৃত Espressif-এর receiver example ব্যাখ্যা করা হয়েছে। ESP32 কীভাবে home router-এর সাথে যুক্ত হয়, Channel State Information (CSI) সংগ্রহ করে, serial port দিয়ে পাঠায় এবং Python script সেটি CSV dataset হিসেবে সংরক্ষণ করে—প্রতিটি ধাপ এখানে তুলে ধরা হয়েছে।

ব্যাখ্যাটি **৬ অক্টোবর ২০২৬** তারিখে এই repository-তে থাকা ফাইলগুলোর ভিত্তিতে লেখা। শুধু source code দেখে বোর্ডে বর্তমানে কোন build flash করা আছে তা নিশ্চিত করা যায় না।

ইংরেজি সংস্করণ: [CodeExplain.md](CodeExplain.md)।

## ১. কোন ফাইল কী কাজ করে?

| ফাইল | কাজ |
| --- | --- |
| [README.md](README.md) | প্রজেক্ট সেটআপের নির্দেশনা এবং Python collector-এর উদাহরণ |
| [app_main.c](../esp-csi/examples/get-started/csi_recv_router/main/app_main.c) | ESP32-তে চালানোর receiver firmware |
| [sdkconfig](../esp-csi/examples/get-started/csi_recv_router/sdkconfig) | ESP-IDF build-এর বর্তমান configuration |
| [Project CMakeLists.txt](../esp-csi/examples/get-started/csi_recv_router/CMakeLists.txt) | ESP-IDF এবং connection helper component যুক্ত করে |
| [collect_csi.py](collect_csi.py) | Serial থেকে CSI পড়ে label-সহ CSV trial সংরক্ষণ করে |
| [test_serial.py](test_serial.py) | অল্প সময় serial output পড়ে connection পরীক্ষা করে |
| [empty_trial_01.csv](dataset/empty/empty_trial_01.csv) | সংগ্রহ করা একটি trial-এর উদাহরণ |

README-তে Python code এবং Espressif example build করার command আছে। ESP32-এর মূল firmware হলো `app_main.c`-এর C code।

## ২. পুরো সিস্টেম কীভাবে কাজ করে?

ESP32 একটি **Wi-Fi station**, অর্থাৎ router-এর access point-এ যুক্ত client হিসেবে কাজ করে। Router থেকে আসা wireless packet receive করার সময় ESP32 channel-এর বৈশিষ্ট্য পরিমাপ করে।

```text
ESP32  ---- ICMP ping request ----> Router/gateway
ESP32  <--- ICMP ping reply ------- Router/gateway
  |
  | উপযুক্ত received packet-এর CSI দেয় Wi-Fi driver
  v
wifi_csi_rx_cb()
  |
  | Connected router-এর MAC মিলিয়ে measurement গ্রহণ করে
  | CSI_DATA row print করে
  v
ESP32 UART -> USB-to-serial chip -> PC COM port
  |
  v
collect_csi.py -> label-সহ CSV -> analysis / machine learning
```

বোর্ডকে receiver বলা হলেও এটি ping request **পাঠায়ও**। সেই request-এর কারণে router নিয়মিত reply পাঠানোর সুযোগ তৈরি হয়। এই ব্যবস্থায় আলাদা ESP32 transmitter বা router-এ বিশেষ firmware লাগানোর প্রয়োজন নেই।

Router সরাসরি তৈরি করা CSI array পাঠায় না। Wireless packet receive করার সময় ESP32-তে channel measurement তৈরি হয়। Espressif-এর ভাষায় CSI হলো Wi-Fi subcarrier-গুলোর channel frequency response। [ESP-IDF CSI documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

## ৩. Firmware কোথা থেকে শুরু হয়: `app_main()`

`app_main.c`-এর প্রায় ২০৬–২২১ নম্বর লাইনে entry point আছে:

```c
void app_main()
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    ESP_ERROR_CHECK(example_connect());

    wifi_csi_init();
    wifi_ping_router_start();
}
```

ধাপগুলোর ক্রম গুরুত্বপূর্ণ:

1. `nvs_flash_init()` system ও Wi-Fi setup-এর জন্য ব্যবহৃত nonvolatile storage প্রস্তুত করে। বিদ্যুৎ চলে গেলেও এই ধরনের storage-এর তথ্য থাকে।
2. `esp_netif_init()` network interface framework প্রস্তুত করে।
3. `esp_event_loop_create_default()` connection পরিবর্তনের মতো event পরিচালনার জন্য default event loop তৈরি করে।
4. `example_connect()` দিয়ে `menuconfig`-এ নির্ধারিত connection স্থাপন করা হয়।
5. `wifi_csi_init()` CSI configuration সেট করে এবং receiver callback register করে।
6. `wifi_ping_router_start()` gateway-তে বারবার ping পাঠানো শুরু করে।

`example_connect()` ESP-IDF-এর `protocol_examples_common` component থেকে আসে। Project-এর CMake file-এ `EXTRA_COMPONENT_DIRS` দিয়ে component-টি যুক্ত করা হয়েছে। তাই Wi-Fi connection তৈরির সব code ও credentials এই `app_main.c`-এর ভিতরে লেখা নেই।

`ESP_ERROR_CHECK(...)` function-এর return value পরীক্ষা করে। Error হলে execution abort করে; এটি নিজে থেকে বারবার চেষ্টা করার loop নয়। এই example-এ NVS initialization ব্যর্থ হলে তা ঠিক করার জন্য আলাদা recovery routine-ও নেই।

`app_main()` শেষ হওয়ার পরও Wi-Fi callback এবং ping session তাদের সংশ্লিষ্ট task-এর মাধ্যমে চলতে থাকে। প্রতিটি measurement নেওয়ার জন্য এখানে আলাদা `while (1)` loop দরকার হয় না।

## ৪. আপনার ESP32-এর জন্য কোন code branch কাজ করে?

একই source file-এ একাধিক ESP32-family chip-এর জন্য code আছে। Compile করার সময় `#if` condition অনুযায়ী প্রয়োজনীয় অংশ নির্বাচিত হয়। বর্তমান `sdkconfig`-এ আছে:

```text
CONFIG_IDF_TARGET="esp32"
CONFIG_ESP_WIFI_CSI_ENABLED=y
```

আপনার ESP32-WROOM-32-এর ক্ষেত্রে মূল **ESP32** target-এর branch কাজ করে। ESP32-C5, C6, C61, S3 এবং C3-এর branch একসাথে চলবে না।

এ কারণেই source file-এ একাধিক CSI configuration এবং output format দেখা যায়। বর্তমান Python collector মূল ESP32 branch-এর **২৫টি column**-এর output অনুযায়ী লেখা।

## ৫. CSI চালু করা: `wifi_csi_init()`

### ৫.১ Training field নির্বাচন

মূল ESP32-এর configuration প্রায় ১৬৬–১৭৪ নম্বর লাইনে:

```c
wifi_csi_config_t csi_config = {
    .lltf_en           = true,
    .htltf_en          = false,
    .stbc_htltf2_en    = false,
    .ltf_merge_en      = true,
    .channel_filter_en = true,
    .manu_scale        = true,
    .shift             = true,
};
```

Wi-Fi packet-এ পরিচিত training signal থাকে। Receiver এই signal ব্যবহার করে channel estimation করে। Router-এর সাথে compatibility রাখার জন্য example-টি **LLTF—Legacy Long Training Field** নির্বাচন করেছে। [ESP-IDF CSI documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

| Setting | Value | এই configuration-এ অর্থ |
| --- | --- | --- |
| `lltf_en` | `true` | Legacy training field-এর CSI output চালু |
| `htltf_en` | `false` | HT-LTF CSI output বন্ধ |
| `stbc_htltf2_en` | `false` | STBC HT-LTF output বন্ধ |
| `ltf_merge_en` | `true` | Driver-এর LTF merge option সেট করা; এতে বন্ধ output field-গুলো চালু হয়ে যায় না |
| `channel_filter_en` | `true` | Driver-এর channel filter option চালু |
| `manu_scale` | `true` | Manual CSI scaling নির্বাচন |
| `shift` | `true` | C-তে numeric shift field-এর মান `1` হয় |

শেষ setting-টি দেখতে Boolean মনে হলেও `shift` একটি numeric field। পাওয়া CSI value-গুলো driver-এর scaling অনুযায়ী measurement; এগুলোকে সরাসরি calibrated physical unit ধরে নেওয়া ঠিক হবে না।

### ৫.২ Router-এর MAC address নেওয়া

```c
static wifi_ap_record_t s_ap_info = {0};
ESP_ERROR_CHECK(esp_wifi_sta_get_ap_info(&s_ap_info));
```

`s_ap_info`-তে connected access point-এর তথ্য রাখা হয়। এর `bssid` হলো সেই access point-এর MAC address। এটি ESP32-এর নিজের MAC বা gateway IP address নয়।

Variable-টি `static`, তাই `wifi_csi_init()` শেষ হলেও এর storage থাকে। Callback-কে এই variable-এর BSSID bytes-এর pointer দেওয়া হয় বলে বিষয়টি গুরুত্বপূর্ণ।

### ৫.৩ Callback register এবং CSI enable করা

```c
ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_config));
ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, s_ap_info.bssid));
ESP_ERROR_CHECK(esp_wifi_set_csi(true));
```

এই তিনটি call যথাক্রমে configuration প্রয়োগ করে, BSSID-কে context হিসেবে দিয়ে callback register করে এবং CSI delivery চালু করে।

Callback-এর `ctx` pointer দিয়ে বোঝা যায় কোন router-এর measurement গ্রহণ করতে হবে। এই source-এ `esp_wifi_set_promiscuous()` call বা channel hopping নেই; এখানে connected access point ব্যবহার করা হয়।

## ৬. Router-কে ping পাঠানো: `wifi_ping_router_start()`

Source-এ আছে:

```c
#define CONFIG_SEND_FREQUENCY 100
```

Ping configuration প্রায় ১৮৭–১৯১ নম্বর লাইনে:

```c
esp_ping_config_t ping_config = ESP_PING_DEFAULT_CONFIG();
ping_config.count             = 0;
ping_config.interval_ms       = 1000 / CONFIG_SEND_FREQUENCY;
ping_config.task_stack_size   = 3072;
ping_config.data_size         = 1;
```

| Setting | কাজ |
| --- | --- |
| `count = 0` | ক্রমাগত ping পাঠানোর অনুরোধ করে |
| `interval_ms = 10` | ১০ ms interval সেট করে; লক্ষ্য প্রায় ১০০টি request/second |
| `task_stack_size = 3072` | Ping task-এর stack size নির্ধারণ করে |
| `data_size = 1` | Protocol header-এর বাইরে ping payload এক byte রাখে |

Function-টি `WIFI_STA_DEF` interface থেকে network information নেয়। তারপর `local_ip.gw`, অর্থাৎ IPv4 gateway-কে target করে:

```c
ping_config.target_addr.u_addr.ip4.addr = ip4_addr_get_u32(&local_ip.gw);
ping_config.target_addr.type = ESP_IPADDR_TYPE_V4;
```

সাধারণ home-router setup-এ gateway হলো router। এরপর session তৈরি ও চালু করা হয়:

```c
esp_ping_callbacks_t cbs = { 0 };
esp_ping_new_session(&ping_config, &cbs, &ping_handle);
esp_ping_start(ping_handle);
```

Ping callback-গুলো খালি রাখা হয়েছে। কারণ CSI নেওয়ার কাজ আলাদা Wi-Fi CSI callback-এ হয়; ping-success callback থেকে CSI বের করা হয় না।

**প্রতি second-এ ১০০টি ping configure করা মানে CSV-তে ঠিক ১০০টি CSI row পাওয়া নিশ্চিত নয়।** Reply আসার সময়, packet loss, task scheduling, serial output এবং parsing-এর কারণে recorded rate বদলাতে পারে। একই access point-এর অন্য উপযুক্ত packet থেকেও CSI row আসতে পারে।

এই example-এ network-information lookup, ping session তৈরি এবং ping start-এর return value পরীক্ষা করা হয়নি। তাই শেষে `return ESP_OK` থাকলেই সব কাজ সফল হয়েছে বলা যায় না।

## ৭. CSI receive করা: `wifi_csi_rx_cb()`

Callback হলো এমন function, যেটি নির্দিষ্ট ঘটনা ঘটলে driver নিজে call করে। এখানে CSI পাওয়া গেলে এই function call হয়:

```c
static void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info)
```

`ctx` stored router BSSID-এর দিকে নির্দেশ করে। `info`-তে CSI buffer, transmitter MAC, metadata, length এবং validity information থাকে।

### ৭.১ তথ্য আছে কি না পরীক্ষা

```c
if (!info || !info->buf) {
    ESP_LOGW(TAG, "<%s> wifi_csi_cb", esp_err_to_name(ESP_ERR_INVALID_ARG));
    return;
}
```

Structure বা buffer না থাকলে warning দিয়ে function ফিরে যায়। এতে অনুপস্থিত data ব্যবহার করা হয় না।

### ৭.২ Router-এর MAC মিলিয়ে নেওয়া

```c
if (memcmp(info->mac, ctx, 6)) {
    return;
}
```

MAC address ছয় byte-এর। দুই address একই হলে `memcmp()` শূন্য দেয়। মিল না থাকলে measurement বাদ দেওয়া হয়।

এটি **MAC address filter**। Code-এ IP protocol, ping identifier বা echo-reply payload পরীক্ষা নেই। ফলে printed প্রতিটি CSI row যে একটি নির্দিষ্ট ping reply-এর জন্য এসেছে, তা নিশ্চিত নয়।

### ৭.৩ Metadata এবং measurement counter

```c
const wifi_pkt_rx_ctrl_t *rx_ctrl = &info->rx_ctrl;
static int s_count = 0;
float compensate_gain = 1.0f;
```

`rx_ctrl` থেকে RSSI, channel, timestamp ইত্যাদি reception information পাওয়া যায়। `s_count` callback-এর একাধিক call-এর মধ্যেও থাকে এবং একটি accepted row print হওয়ার পর বাড়ে।

Printed `id` হলো এই স্থানীয় measurement counter। এটি Wi-Fi packet sequence number বা ICMP sequence number নয়। Firmware restart হলে এটি আবার শুরু হয়। Print হওয়ার আগেই হারিয়ে যাওয়া measurement শুধু এই counter দেখে শনাক্ত করা যায় না।

### ৭.৪ Gain-control code আপনার target-এ চলে কি?

Source-এ কিছু নতুন chip target-এর জন্য `CONFIG_GAIN_CONTROL` define করা আছে। মূল ESP32 target-এর জন্য তা define করা নেই। তাই বর্তমান target-এ gain recording ও compensation block কার্যকর হয় না এবং `compensate_gain` থাকে `1.0f`।

যেসব target-এ block-টি চালু, সেগুলোতে প্রথম ১০০টি accepted measurement-এর gain তথ্য record করা হয় এবং count ১০০ হলে baseline নেওয়া হয়। আলাদা `CONFIG_FORCE_GAIN = 0` থাকার কারণে forced gain বন্ধ থাকে।

আপনার ESP32-WROOM-32-এর ক্ষেত্রে source-এ code দেখা যাচ্ছে বলেই প্রথম ১০০টি row দিয়ে এই gain calibration হচ্ছে ধরে নেওয়া যাবে না।

### ৭.৫ Serial-এ data print করা

প্রথম accepted measurement-এ header print হয়। এরপর metadata এবং CSI array print করা হয়:

```c
ets_printf(",%d,%d,\"[%d", info->len, info->first_word_invalid,
           (int16_t)(compensate_gain * info->buf[0]));
for (int i = 1; i < info->len; i++) {
    ets_printf(",%d", (int16_t)(compensate_gain * info->buf[i]));
}
ets_printf("]\"\n");
s_count++;
```

Array-তে comma আছে বলে পুরো array CSV quote-এর মধ্যে রাখা হয়। এই firmware value export করে; amplitude, phase, feature বা human-presence prediction হিসাব করে না।

## ৮. Serial output-এর ২৫টি column

মূল ESP32 branch নিচের ক্রমে column পাঠায়। পড়ার সুবিধায় এখানে একাধিক লাইনে দেখানো হয়েছে; firmware প্রতিটি record এক লাইনে print করে।

```text
type,id,mac,rssi,rate,sig_mode,mcs,bandwidth,smoothing,
not_sounding,aggregation,stbc,fec_coding,sgi,noise_floor,
ampdu_cnt,channel,secondary_channel,local_timestamp,ant,
sig_len,rx_format,len,first_word,data
```

| Column বা group | অর্থ |
| --- | --- |
| `type` | `CSI_DATA`; Python এই marker দেখে row নির্বাচন করে |
| `id` | Accepted measurement-এর স্থানীয় counter |
| `mac` | CSI information-এর সাথে পাওয়া MAC address |
| `rssi` | Received signal strength-এর metadata |
| `rate`, `sig_mode`, `mcs`, `bandwidth` | PHY rate ও packet format-এর metadata; `rate` encoded value, সরাসরি Mbps নয় |
| `smoothing`, `not_sounding`, `aggregation`, `stbc`, `fec_coding`, `sgi` | Driver-এর packet-property field |
| `noise_floor`, `ampdu_cnt` | Noise ও aggregation-সংক্রান্ত তথ্য |
| `channel`, `secondary_channel` | Receive করা channel-এর তথ্য |
| `local_timestamp` | ESP32 reception timestamp, microsecond এককে; PC-এর wall-clock time নয় |
| `ant` | Receive antenna-এর metadata |
| `sig_len` | Received packet-এর length metadata; CSI buffer length থেকে আলাদা |
| `rx_format` | এই ESP32 branch-এ আবার `rx_ctrl->sig_mode` print করা হয়েছে |
| `len` | Export করা CSI byte-এর সংখ্যা |
| `first_word` | `info->first_word_invalid`-এর printed value |
| `data` | Quote-এর মধ্যে CSI value-এর list |

Timestamp-সহ reception metadata driver-এর receive-control structure থেকে আসে। Field-এর বিস্তারিত অর্থ ও target-specific তথ্যের জন্য [ESP-IDF Wi-Fi API reference](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html) দেখুন।

Header একবারই print হয়। Python নিজে column name নির্ধারণ করে এবং `CSI_DATA,` দিয়ে শুরু না হওয়ায় firmware-এর header বাদ দেয়।

## ৯. CSI array কীভাবে বুঝবেন?

এই ESP32-তে প্রতিটি complex CSI entry দুইটি signed byte দিয়ে তৈরি। প্রথমটি imaginary part, দ্বিতীয়টি real part:

```text
Buffer = [I0, R0, I1, R1, I2, R2, ...]
H_k    = R_k + j I_k
```

এখানে `R_k` real part এবং `I_k` imaginary part। Amplitude ও phase:

```text
amplitude_k = sqrt(R_k² + I_k²)
phase_k     = atan2(I_k, R_k)
```

উদাহরণ CSV-এর প্রথম row-তে `csi_len = 128` আছে। অর্থাৎ validity mask দেওয়ার আগে ১২৮ byte থেকে ৬৪টি complex entry পাওয়া যায়। এর মানে ১২৮টি subcarrier নয়; প্রতিটি entry যে ব্যবহারযোগ্য active tone, সেটিও নয়। [ESP-IDF CSI layout documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

### ৯.১ `first_word` কেন গুরুত্বপূর্ণ?

`first_word_invalid` true হলে ESP32-এর hardware limitation-এর কারণে CSI-এর প্রথম **চার byte** invalid। অর্থাৎ প্রথম দুইটি complex entry ব্যবহারযোগ্য নয়। Firmware সেগুলোও print করে এবং Python flag-টি `first_word` নামে রাখে। [ESP-IDF validity documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

আপনার example row-তে `first_word = 1`। তাই সেই row-এর প্রথম চারটি array value valid CSI হিসেবে ব্যবহার করা উচিত নয়।

Array position বজায় রেখে invalid value mask করার উদাহরণ:

```python
import ast
import numpy as np

# row হলো saved dataset-এর একটি row।
values = np.asarray(ast.literal_eval(row["csi_data"]), dtype=np.float64)

if len(values) != int(row["csi_len"]) or len(values) % 2:
    raise ValueError("Unexpected CSI buffer length")

if int(row["first_word"]):
    values[:4] = np.nan

imag = values[0::2]
real = values[1::2]
amplitude = np.hypot(real, imag)
phase = np.arctan2(imag, real)
```

এটি analysis-এর জন্য উদাহরণ; বর্তমান collector এই হিসাব চালায় না। এখানে invalid first word mask করা হয়েছে, কিন্তু পূর্ণ subcarrier mask বা phase calibration করা হয়নি।

### ৯.২ Array index ও physical subcarrier number

Array-এর position মানেই physical subcarrier number নয়। Mapping packet ও channel metadata-এর উপর নির্ভর করে। কিছু position null বা guard tone-এর জন্য থাকে। Physical subcarrier label দেওয়ার আগে Espressif-এর layout table অনুযায়ী mapping করতে হবে। [ESP-IDF subcarrier table](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

তাই README-র basic plot-এ `CSI Index` label ব্যবহার করা যুক্তিসঙ্গত। Time-series তুলনায় একই position-এর অর্থ বজায় রাখতে common validity mask রাখা ভালো; প্রতিটি packet থেকে ভিন্ন entry সরিয়ে ফেললে alignment নষ্ট হতে পারে।

## ১০. Python-এ data সংগ্রহ: `collect_csi.py`

বর্তমান setting:

```python
PORT = "COM3"
BAUD_RATE = 921600
DURATION = 60
```

### ১০.১ `parse_csi()` কী করে?

1. শুধু `CSI_DATA,` দিয়ে শুরু হওয়া line নেয়।
2. `csv.reader()` দিয়ে row parse করে, যাতে quote-এর মধ্যে থাকা array একটিই field থাকে।
3. ঠিক ২৫টি field আছে কি না পরীক্ষা করে।
4. `CSI_COLUMNS` অনুযায়ী field-এর নাম বসায়।
5. প্রয়োজনীয় metadata integer-এ রূপান্তর করে।
6. `ast.literal_eval()` দিয়ে array string-কে Python list করে।
7. Parsing ব্যর্থ হলে `None` ফেরত দেয়।

`ast.literal_eval()` literal parse করে; arbitrary Python expression execute করে না। বর্তমান parser list-এর length `len`-এর সমান কি না, element-এর type কী, অথবা first word invalid কি না—এসব অতিরিক্ত পরীক্ষা করে না।

Serial-এর সব metadata CSV-তে রাখা হয় না। MCS, bandwidth এবং signal mode-এর মতো field temporary dictionary-তে আসে, কিন্তু saved dataset-এ লেখা হয় না।

### ১০.২ একটি trial record করা

`collect(label, trial)` প্রথমে `dataset/<label>/` folder তৈরি করে। ENTER দেওয়ার পর serial port খোলে, এক second অপেক্ষা করে এবং নির্ধারিত সময় ধরে line পড়ে।

প্রতিটি accepted record-এর সাথে label, trial number এবং PC-তে মাপা elapsed time যোগ করে। Recording চলার সময় row memory-তে থাকে; শেষে CSV-তে লেখা হয়।

Saved column-গুলো:

```text
label,trial,elapsed_time,packet_id,mac,rssi,channel,
local_timestamp,csi_len,first_word,csi_data
```

`elapsed_time` PC-তে row process করার সময় মাপা হয়। `local_timestamp` ESP32-তে packet reception-এর সাথে সম্পর্কিত। Serial buffering ও processing delay থাকায় দুইটি timestamp এক clock-এর সময় নয়।

শুরুতে এক second অপেক্ষা করা serial buffer flush করে না এবং Wi-Fi ready হওয়ার নিশ্চয়তাও দেয় না। Example trial-এর প্রথম saved row-এর elapsed time প্রায় ৩.৩৮ second; অর্থাৎ measurement সঙ্গে সঙ্গে আসতেই হবে এমন নয়।

### ১০.৩ Label ও filename

`empty`, `person1` ইত্যাদি label ব্যবহারকারী দেন। Receiver নিজে label তৈরি করে না বা room empty কি না যাচাই করে না।

প্রতিবার script চালালে `trial = 1` থেকে শুরু হয়। Output file write mode-এ খোলা হয়। তাই একই label ও trial filename আবার ব্যবহার করলে আগের recording overwrite হতে পারে। Relative `dataset` path এই folder-এ রাখতে script `Actual-Router` থেকে চালাতে হবে।

### ১০.৪ কোনো row না পেলে diagnostics

কোনো row save না হলে script মোট serial line, `CSI_DATA` line, parse failure, port/baud এবং পাওয়া গেলে প্রথম serial line দেখায়।

এতে serial data একেবারেই আসছে না, নাকি data আসলেও expected format মিলছে না—তা আলাদা করে বোঝা যায়। তবে প্রতিটি transmitted row record হয়েছে কি না এই diagnostics থেকে নিশ্চিত হওয়া যায় না।

## ১১. Baud rate নিয়ে বর্তমান অমিল

পরীক্ষা করা ফাইলগুলোতে নিচের মান আছে:

| ফাইল বা setting | Baud rate |
| --- | --- |
| `Actual-Router/README.md` | 115200 |
| `Actual-Router/test_serial.py` | 115200 |
| `Actual-Router/collect_csi.py` | 921600 |
| Receiver `sdkconfig`: `CONFIG_ESP_CONSOLE_UART_BAUDRATE` | 921600 |

বর্তমান collector এবং build configuration মিলে যায়। README ও serial test-এ আলাদা মান আছে। বোর্ডে যে firmware flash করা আছে তার console baud অনুযায়ী serial reader-এর baud দিতে হবে।

Flash command-এর `-b` option upload connection-এর baud নির্ধারণ করে। এটি নিজে firmware-এর console baud configuration বদলায় না।

Serial throughput-ও গুরুত্বপূর্ণ। UART 8N1 framing ধরলে একটি character পাঠাতে প্রায় দশ bit লাগে:

```text
115200 baud -> প্রায় 11,520 character/second
921600 baud -> প্রায় 92,160 character/second
```

উদাহরণ হিসেবে একটি row ৬০০ character হলে এবং প্রতি second-এ ১০০টি row পাঠালে প্রায় ৬০,০০০ character/second প্রয়োজন হবে। এটি illustrative হিসাব; actual row length ও rate বদলাতে পারে। তবে এতে বোঝা যায় কেন বেশি rate-এ পুরো CSI array পাঠানো 115200 baud-এর capacity ছাড়িয়ে যেতে পারে।

## ১২. Human presence detection-এর সাথে সম্পর্ক

মানুষের উপস্থিতি router থেকে ESP32 পর্যন্ত signal-এর reflection, absorption এবং multipath পরিবর্তন করতে পারে। Collected CSI দিয়ে পরে label অনুযায়ী বিভিন্ন condition-এর channel measurement তুলনা করা যায়।

কাজের ধাপগুলো:

```text
Receiver firmware: channel measurement সংগ্রহ ও export
Python collector:  experiment label যোগ করে trial save
Analysis:          invalid data mask করে time-series তুলনা
Model:             feature শিখে presence prediction evaluate
```

এই receiver firmware-এ human detector, activity classifier, participant শনাক্ত করার logic, amplitude calculation বা phase calculation নেই। শুধু CSI পরিবর্তন দেখা গেলেই মানুষই পরিবর্তনের কারণ—এমন সিদ্ধান্ত দেওয়া যায় না। Controlled experiment ও evaluation দরকার।

আপনার experiment-এ router ও ESP32-এর position একই রাখুন, activity ও recording condition স্পষ্ট করুন এবং একাধিক স্বাধীন trial তুলনা করুন। Model evaluate করার সময় পুরো trial বা session আলাদা করে train/test ভাগ করলে পাশাপাশি measurement থেকে data leakage হওয়ার ঝুঁকি কমে।

## ১৩. বর্তমান implementation-এর সীমাবদ্ধতা ও উন্নতির সুযোগ

নিচের বিষয়গুলো বর্তমান code সম্পর্কে পর্যবেক্ষণ; এগুলো ইতোমধ্যে প্রয়োগ করা পরিবর্তন নয়।

- **Callback-এর কাজ:** Callback সরাসরি পুরো array print করে। Espressif-এর নির্দেশনা অনুযায়ী CSI callback Wi-Fi task-এ চলে; দীর্ঘ কাজের জন্য data queue-তে দিয়ে lower-priority task-এ processing করা ভালো। এমন implementation-এ callback ফিরে যাওয়ার আগে buffer ও metadata application-এর নিজস্ব storage-এ copy করতে হবে। [ESP-IDF callback guidance](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information-configure)
- **Sampling interval:** Configured ping interval থাকলেও CSI sample পুরোপুরি সমান ব্যবধানে আসবে না। Time-dependent analysis-এর আগে timestamp থেকে actual interval পরীক্ষা করা প্রয়োজন।
- **Invalid data:** Invalid first-word value export ও save হয়। Preprocessing-এ flag অনুযায়ী ব্যবস্থা নিতে হবে।
- **Metadata:** Saved CSV থেকে কিছু PHY field বাদ পড়ে। সেগুলো রাখলে packet-format পরিবর্তন বুঝতে সুবিধা হতে পারে।
- **Connection পরিবর্তন:** Initialization-এর সময় BSSID filter ও gateway target নেওয়া হয়। অন্য access point-এ roaming বা gateway বদলালে সেগুলো refresh করার explicit logic এই file-এ নেই।
- **Error reporting:** Ping setup-এর return value check হয় না এবং success/timeout জানানোর ping-result callback নেই।
- **File সংরক্ষণ:** প্রতিবার program চালালে trial numbering আবার শুরু হয়। Existing filename পরীক্ষা করলে আগের trial রক্ষা করা সহজ হবে।
- **Documentation:** README ও serial test-এর baud deployed firmware-এর সাথে মিলিয়ে রাখা দরকার।

## ১৪. তথ্যসূত্র

- [Local receiver firmware](../esp-csi/examples/get-started/csi_recv_router/main/app_main.c): receiver implementation-এর মূল source।
- [Local Python collector](collect_csi.py): parsing, label এবং CSV behavior-এর মূল source।
- [ESP-IDF v5.5 Wi-Fi CSI guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information): CSI representation, validity ও layout।
- [ESP-IDF v5.5 Wi-Fi API reference](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html): driver API ও structure-এর ব্যাখ্যা।

এই নথিতে দেওয়া line number পর্যালোচনার সময়কার source অনুযায়ী। Firmware edit করলে line number বদলাতে পারে।
