# ESP32 Router CSI Receiver: Code Explanation

This document explains the Espressif receiver example used by this project: how the ESP32 connects to a home router, obtains Channel State Information (CSI), prints it over serial, and passes it to the Python dataset collector.

The explanation is based on the files currently in this repository, reviewed on **6 October 2026**. These files describe the intended firmware; checking source files alone cannot confirm which build is currently flashed onto the physical board.

## 1. Files involved

| File | Role |
| --- | --- |
| [README.md](README.md) | Setup instructions and an example Python collector |
| [app_main.c](../esp-csi/examples/get-started/csi_recv_router/main/app_main.c) | Actual ESP32 receiver firmware |
| [sdkconfig](../esp-csi/examples/get-started/csi_recv_router/sdkconfig) | Current ESP-IDF build configuration |
| [Project CMakeLists.txt](../esp-csi/examples/get-started/csi_recv_router/CMakeLists.txt) | Loads ESP-IDF and the shared connection helper component |
| [collect_csi.py](collect_csi.py) | Reads serial CSI rows and saves labelled CSV trials |
| [test_serial.py](test_serial.py) | Prints received serial lines for a short connection test |
| [empty_trial_01.csv](dataset/empty/empty_trial_01.csv) | Example recorded trial |

The README contains Python code and commands for building the Espressif example. The firmware itself is the C code in `app_main.c`.

## 2. Overall design

The ESP32 operates as a Wi-Fi station, meaning a client connected to the router's access point. The router supplies incoming Wi-Fi traffic, while the ESP32 measures the channel and exports measurements.

```text
                    Wireless link
ESP32  ---- ICMP ping request ----> Router/gateway
ESP32  <--- ICMP ping reply ------- Router/gateway
  |
  | Wi-Fi driver provides CSI for eligible received packets
  v
wifi_csi_rx_cb()
  |
  | Keep measurements matching the connected router's MAC
  | Print CSI_DATA rows
  v
ESP32 UART -> USB-to-serial chip -> PC COM port
  |
  v
collect_csi.py -> labelled CSV -> analysis / machine learning
```

Although the board is called the **receiver**, it also transmits ping requests. Those requests encourage the router to send replies regularly. A second ESP32 transmitter and special router firmware are not required by this design.

The router does not send a ready-made CSI array. CSI is a measurement made at the ESP32 while receiving a wireless packet. Espressif describes it as the channel frequency response of Wi-Fi subcarriers. [ESP-IDF CSI documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

## 3. Startup: `app_main()`

The firmware entry point is near lines 206–221 of `app_main.c`:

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

The sequence matters:

1. `nvs_flash_init()` initializes nonvolatile storage used by the system and Wi-Fi setup.
2. `esp_netif_init()` initializes the network interface framework.
3. `esp_event_loop_create_default()` creates the event loop used for events such as network connection changes.
4. `example_connect()` establishes the connection configured through `menuconfig`.
5. `wifi_csi_init()` configures CSI and registers the receiver callback.
6. `wifi_ping_router_start()` starts the repeated gateway pings.

`example_connect()` comes from ESP-IDF's `protocol_examples_common` component, which the project-level CMake file includes through `EXTRA_COMPONENT_DIRS`. The Wi-Fi credentials and connection implementation are therefore not written directly inside this `app_main.c` file.

`ESP_ERROR_CHECK(...)` checks a function's return value and aborts on an error. It is not a retry loop. This example also does not contain a dedicated recovery routine for an NVS initialization failure.

Once `app_main()` finishes, the registered Wi-Fi callback and the ping session continue operating through their underlying tasks. There is no need for a `while (1)` loop here to receive each measurement.

## 4. Target-specific code: which branch applies?

This source supports multiple ESP32-family chips through compile-time `#if` conditions. The current `sdkconfig` selects:

```text
CONFIG_IDF_TARGET="esp32"
CONFIG_ESP_WIFI_CSI_ENABLED=y
```

For the ESP32-WROOM-32 setup, the original **ESP32** branches apply. The sections for ESP32-C5, C6, C61, S3, and C3 are not all executed together.

This distinction explains why the file contains different CSI configuration structures and output formats. The Python collector is written for the 25-column output produced by the original ESP32 branch.

## 5. CSI configuration: `wifi_csi_init()`

### 5.1 Select the training fields

For the original ESP32, the configuration near lines 166–174 is:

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

Wi-Fi packets contain training fields used for channel estimation. This example selects **LLTF**, the Legacy Long Training Field, for compatibility with routers. [ESP-IDF CSI documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

| Setting | Value | Meaning in this configuration |
| --- | --- | --- |
| `lltf_en` | `true` | Enable legacy training-field CSI |
| `htltf_en` | `false` | Disable the HT-LTF CSI output |
| `stbc_htltf2_en` | `false` | Disable the STBC HT-LTF output |
| `ltf_merge_en` | `true` | Set the driver's LTF merge option; do not interpret this as enabling the disabled output fields |
| `channel_filter_en` | `true` | Enable the driver's channel filter option |
| `manu_scale` | `true` | Select manual CSI scaling |
| `shift` | `true` | Initialize the numeric shift field to `1` in C |

The last setting looks like a Boolean assignment, but the shift field is numeric. The resulting CSI values should be treated as driver-scaled measurements, not calibrated physical units.

### 5.2 Obtain the router's MAC address

```c
static wifi_ap_record_t s_ap_info = {0};
ESP_ERROR_CHECK(esp_wifi_sta_get_ap_info(&s_ap_info));
```

`s_ap_info` holds information about the connected access point. Its `bssid` is the access point's MAC address. It is not the ESP32's own MAC address or the router's gateway IP address.

The variable is `static`, so its storage survives after `wifi_csi_init()` returns. This matters because the callback is given a pointer to its BSSID bytes.

### 5.3 Register and enable the receiver

```c
ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_config));
ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, s_ap_info.bssid));
ESP_ERROR_CHECK(esp_wifi_set_csi(true));
```

These calls apply the configuration, register `wifi_csi_rx_cb()` with the BSSID as its context, and enable CSI delivery.

The context pointer lets the callback know which router to accept. This source does not call `esp_wifi_set_promiscuous()` or implement channel hopping; its design uses the connected access point.

## 6. Generate traffic: `wifi_ping_router_start()`

The example defines:

```c
#define CONFIG_SEND_FREQUENCY 100
```

The ping configuration near lines 187–191 is:

```c
esp_ping_config_t ping_config = ESP_PING_DEFAULT_CONFIG();
ping_config.count             = 0;
ping_config.interval_ms       = 1000 / CONFIG_SEND_FREQUENCY;
ping_config.task_stack_size   = 3072;
ping_config.data_size         = 1;
```

| Setting | Effect |
| --- | --- |
| `count = 0` | Request continuous pinging |
| `interval_ms = 10` | Configure a 10 ms interval, targeting roughly 100 requests per second |
| `task_stack_size = 3072` | Set the ping task stack size |
| `data_size = 1` | Use a one-byte ping payload, in addition to protocol headers |

The function obtains the station's network information using `WIFI_STA_DEF` and sets the target to `local_ip.gw`, the IPv4 gateway:

```c
ping_config.target_addr.u_addr.ip4.addr = ip4_addr_get_u32(&local_ip.gw);
ping_config.target_addr.type = ESP_IPADDR_TYPE_V4;
```

In the normal home-router setup, the gateway is the router. The firmware then creates and starts the session:

```c
esp_ping_callbacks_t cbs = { 0 };
esp_ping_new_session(&ping_config, &cbs, &ping_handle);
esp_ping_start(ping_handle);
```

The ping callbacks are empty because CSI processing occurs in the separate Wi-Fi CSI callback. The firmware does not extract CSI through a ping-success callback.

**100 configured pings per second does not guarantee 100 saved CSI rows per second.** Reply timing, packet loss, task scheduling, serial output, and parsing can affect the recorded rate. Other eligible packets from the same access point can also produce rows.

The example does not check the return values of the network-information lookup, session creation, or ping start calls. Therefore, the final `return ESP_OK` alone does not prove those operations succeeded.

## 7. Receive measurements: `wifi_csi_rx_cb()`

The callback signature is:

```c
static void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info)
```

`ctx` points to the stored router BSSID. `info` contains the measurement buffer, transmitter MAC, metadata, length, and validity information.

### 7.1 Reject missing information

```c
if (!info || !info->buf) {
    ESP_LOGW(TAG, "<%s> wifi_csi_cb", esp_err_to_name(ESP_ERR_INVALID_ARG));
    return;
}
```

This prevents the callback from using a missing structure or buffer.

### 7.2 Filter by router MAC address

```c
if (memcmp(info->mac, ctx, 6)) {
    return;
}
```

A MAC address has six bytes. `memcmp()` returns zero when the bytes match; a nonzero result causes this measurement to be discarded.

The important distinction is that this is a **MAC filter**, not an ICMP packet filter. There is no check of the IP protocol, ping identifier, or echo-reply payload. Pings provide traffic, but a printed row is not guaranteed to correspond to exactly one ping reply.

### 7.3 Access metadata and maintain a counter

```c
const wifi_pkt_rx_ctrl_t *rx_ctrl = &info->rx_ctrl;
static int s_count = 0;
float compensate_gain = 1.0f;
```

`rx_ctrl` supplies reception metadata such as RSSI, channel, and timestamp. `s_count` persists across callback calls and increments after an accepted row is printed.

The printed `id` is this local measurement counter. It is not the Wi-Fi sequence number or ICMP sequence number. It restarts when the firmware restarts, and dropped measurements before printing cannot be detected from this counter alone.

### 7.4 Gain-control branches

The source defines `CONFIG_GAIN_CONTROL` for selected newer chip targets, but not for the original ESP32. Consequently, the gain-recording and compensation block is not active for the current target, and `compensate_gain` remains `1.0f`.

For supported targets, that block records gain information during the first 100 accepted measurements and obtains a baseline at count 100. Forced gain is separately disabled by `CONFIG_FORCE_GAIN = 0`.

For this project's original ESP32, do not assume the first 100 rows perform that gain calibration merely because the code is visible in the file.

### 7.5 Print the header and values

On the first accepted measurement, the callback prints a header. It then uses `ets_printf()` to print metadata followed by the CSI array:

```c
ets_printf(",%d,%d,\"[%d", info->len, info->first_word_invalid,
           (int16_t)(compensate_gain * info->buf[0]));
for (int i = 1; i < info->len; i++) {
    ets_printf(",%d", (int16_t)(compensate_gain * info->buf[i]));
}
ets_printf("]\"\n");
s_count++;
```

The array is enclosed in CSV quotes because it contains commas. The firmware exports the values without calculating amplitude, phase, features, or a human-presence prediction.

## 8. Serial output format

The original ESP32 branch outputs these **25 columns**, in this order:

```text
type,id,mac,rssi,rate,sig_mode,mcs,bandwidth,smoothing,
not_sounding,aggregation,stbc,fec_coding,sgi,noise_floor,
ampdu_cnt,channel,secondary_channel,local_timestamp,ant,
sig_len,rx_format,len,first_word,data
```

| Column or group | Interpretation |
| --- | --- |
| `type` | `CSI_DATA`, the marker used by Python |
| `id` | Local accepted-measurement counter |
| `mac` | MAC address supplied with the CSI measurement |
| `rssi` | Received signal strength metadata |
| `rate`, `sig_mode`, `mcs`, `bandwidth` | Driver PHY rate and packet-format metadata; `rate` is an encoded value, not automatically Mbps |
| `smoothing`, `not_sounding`, `aggregation`, `stbc`, `fec_coding`, `sgi` | Driver packet-property fields |
| `noise_floor`, `ampdu_cnt` | Noise and aggregation-related metadata |
| `channel`, `secondary_channel` | Reception channel information |
| `local_timestamp` | ESP32 reception timestamp, in microseconds; not PC wall-clock time |
| `ant` | Receive antenna metadata |
| `sig_len` | Received packet length metadata, separate from CSI-buffer length |
| `rx_format` | In this ESP32 branch, the code prints `rx_ctrl->sig_mode` again |
| `len` | Number of CSI bytes exported |
| `first_word` | Printed value of `info->first_word_invalid` |
| `data` | Quoted list of CSI values |

Reception metadata, including timestamps, comes from the driver's receive-control structure. Consult the [ESP-IDF Wi-Fi API reference](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html) for field definitions and target-specific details.

The header is emitted once, not before every row. Python supplies its own column names and ignores the firmware header because it does not start with `CSI_DATA,`.

## 9. Understanding the CSI array

For this ESP32, each complex CSI entry consists of two signed bytes, with the imaginary part first and real part second. If `I_k` and `R_k` denote those values:

```text
Buffer = [I0, R0, I1, R1, I2, R2, ...]
H_k    = R_k + j I_k
```

The amplitude and phase are:

```text
amplitude_k = sqrt(R_k² + I_k²)
phase_k     = atan2(I_k, R_k)
```

The example CSV's first row has `csi_len = 128`: 128 bytes represent 64 complex entries before validity masking. This does not mean there are 128 subcarriers, or that every entry is a useful active tone. [ESP-IDF CSI layout documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

### 9.1 Invalid first word

If `first_word_invalid` is true, the first **four bytes** are invalid because of an ESP32 hardware limitation. That corresponds to two complex entries. The firmware prints them anyway, and Python preserves the flag as `first_word`. [ESP-IDF validity documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

Your example row has `first_word = 1`, so its first four array values should not be used as valid CSI measurements.

For analysis, preserving array positions with a mask is helpful:

```python
import ast
import numpy as np

# row is a row from the saved dataset.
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

This is an analysis example, not code currently executed by the collector. It masks the invalid first word but does not implement a complete subcarrier mask or phase calibration.

### 9.2 Array index versus physical subcarrier

An array position is not automatically a physical subcarrier number. Mapping depends on packet and channel metadata; some positions are null or guard tones. Use Espressif's layout table before assigning physical subcarrier labels. [ESP-IDF subcarrier table](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information)

The README's plot label `CSI Index` is therefore an appropriate basic description. For consistent time-series comparisons, retain a common validity mask rather than removing a different set of entries from each packet.

## 10. Python collection: `collect_csi.py`

The current settings are:

```python
PORT = "COM3"
BAUD_RATE = 921600
DURATION = 60
```

### 10.1 Parse serial rows

`parse_csi()` performs the following steps:

1. Accept only lines beginning with `CSI_DATA,`.
2. Use `csv.reader()` so the quoted array remains one field.
3. Require exactly 25 fields.
4. Match the fields to `CSI_COLUMNS`.
5. Convert selected metadata to integers.
6. Convert the array string to a Python list using `ast.literal_eval()`.
7. Return `None` if parsing fails.

`ast.literal_eval()` parses a literal rather than executing arbitrary Python expressions. The current parser does not additionally check the list length against `len`, its element types, or whether the first word is invalid.

The script retains only part of the serial metadata. Fields such as MCS, bandwidth, and signal mode are parsed into the temporary dictionary but not written to the saved dataset.

### 10.2 Record a trial

`collect(label, trial)` creates `dataset/<label>/`, waits for ENTER, opens serial, waits one second, and then reads for the configured duration.

For each accepted record, it adds the label, trial number, and PC elapsed time. Rows stay in memory until collection ends, after which they are written to CSV.

The saved columns are:

```text
label,trial,elapsed_time,packet_id,mac,rssi,channel,
local_timestamp,csi_len,first_word,csi_data
```

`elapsed_time` is measured on the PC when a row is processed. `local_timestamp` is associated with reception on the ESP32. Serial buffering and processing delay mean they are not interchangeable clocks.

The one-second initial wait is not a serial-buffer flush or a guarantee that Wi-Fi is ready. The example trial's first saved row has an elapsed time of about 3.38 seconds, illustrating that measurements need not arrive immediately.

### 10.3 Labels and filenames

Labels such as `empty` and `person1` come from the person operating the script. The receiver does not generate them or verify the room condition.

The script starts with `trial = 1` each time it runs and opens the output file in write mode. Repeating the same label and trial filename can overwrite an existing recording. Run it from `Actual-Router` if you want the relative `dataset` path to resolve to this folder.

### 10.4 Diagnostics

If no rows are saved, the script reports total serial lines, detected CSI lines, parse failures, port and baud, and the first received line when available.

This helps distinguish no serial data from serial data that does not match the expected format. These diagnostics do not establish whether every transmitted row was successfully recorded.

## 11. Baud-rate mismatch in the documentation

The inspected files currently disagree:

| Location | Baud rate |
| --- | --- |
| `Actual-Router/README.md` | 115200 |
| `Actual-Router/test_serial.py` | 115200 |
| `Actual-Router/collect_csi.py` | 921600 |
| Receiver `sdkconfig`: `CONFIG_ESP_CONSOLE_UART_BAUDRATE` | 921600 |

The collector and current build configuration match each other. The README and serial test describe a different baud setting. Use the baud configured in the firmware actually flashed onto the board.

The `-b` option used during flashing controls the upload connection; it does not itself change the firmware's console baud configuration.

Serial throughput also matters. Assuming UART 8N1 framing, each character takes about ten transmitted bits:

```text
115200 baud -> approximately 11,520 characters per second
921600 baud -> approximately 92,160 characters per second
```

For an illustrative 600-character row at 100 rows per second, the output would require about 60,000 characters per second. Actual row lengths and rates vary, but this explains why exporting full arrays at a high measurement rate can exceed 115200-baud capacity.

## 12. How these measurements relate to human presence

Human presence can change reflection, absorption, and multipath along the router-to-ESP32 link. The collected CSI lets later analysis compare how the measured channel varies between labelled conditions.

The complete task has separate stages:

```text
Receiver firmware: collect and export channel measurements
Python collector:  attach experiment labels and save trials
Analysis:          mask invalid data and inspect time-series differences
Model:             learn features and evaluate presence predictions
```

There is no human detector, activity classifier, participant identifier, amplitude calculation, or phase calculation in this receiver firmware. A visible CSI change by itself does not establish that a person caused it; interpretation depends on controlled experiments and evaluation.

For this project, keep router and ESP32 positions consistent, define activities and recording conditions clearly, and compare multiple independent trials. When evaluating a model, keep whole trials or sessions separate between training and testing to reduce leakage from adjacent measurements.

## 13. Implementation limitations and possible improvements

These are observations about the current example, not changes already applied:

- **Callback work:** The callback prints the complete array directly. Espressif says CSI callbacks run in the Wi-Fi task and recommends passing data to a queue for processing in a lower-priority task. A production implementation could copy the buffer and metadata into application-owned storage before the callback returns. [ESP-IDF CSI callback guidance](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information-configure)
- **Timing:** Pinging at a configured interval does not make CSI samples perfectly uniform. Estimate recorded sampling intervals from timestamps before applying time-dependent analysis.
- **Validity:** Invalid first-word values are exported and saved. Preprocessing must handle the flag.
- **Metadata:** The saved CSV drops several PHY fields that would help explain packet-format differences. Retaining them could improve later analysis.
- **Connection changes:** The BSSID filter and gateway target are captured during initialization. This file contains no explicit logic to refresh them after roaming to another access point or a gateway change.
- **Error reporting:** Ping setup return values are not checked, and no ping-result callbacks report success or timeout.
- **File handling:** Automatic trial numbering restarts each program run. Checking for existing filenames would help protect earlier trials.
- **Documentation:** Align the README and serial-test baud with the deployed firmware.

## 14. Source references

- [Local Espressif receiver firmware](../esp-csi/examples/get-started/csi_recv_router/main/app_main.c): primary source for the implementation described here.
- [Local collector](collect_csi.py): primary source for parsing, labelling, and CSV behavior.
- [ESP-IDF v5.5 Wi-Fi CSI guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information): CSI representation, validity, and layout.
- [ESP-IDF v5.5 Wi-Fi API reference](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html): driver APIs and structures.

Line numbers mentioned above refer to the source reviewed for this document and may change as the firmware is edited.
