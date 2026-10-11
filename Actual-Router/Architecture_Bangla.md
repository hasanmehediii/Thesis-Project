# Router + ESP32 CSI: Architecture ও যোগাযোগের diagram

পর্যালোচনা: **১০ অক্টোবর ২০২৬**। ভিত্তি: local ESP32 target-এর `csi_recv_router`, ESP-IDF v5.5 connection helper, `collect_csi.py` এবং analysis notebook। বিস্তারিত: [CodeExplain_Bangla.md](CodeExplain_Bangla.md)।

Mermaid সমর্থন করে এমন Markdown preview-তে diagram render হবে। Node-এর বাংলা ব্যাখ্যার সঙ্গে code-এর আসল function name রাখা হয়েছে, যাতে source-এর সঙ্গে মিলিয়ে পড়া যায়।

## ১. বর্তমান system architecture

```mermaid
flowchart TB
    subgraph NET["Router ও wireless পরিবেশ"]
        AP["TP-Link 2.4 GHz AP / home router"]
        ENV["ঘর, দেয়াল, আসবাব ও মানবদেহ<br/>multipath / reflection / absorption"]
    end

    subgraph BOARD["ESP32-WROOM-32: বর্তমান firmware"]
        INIT["app_main<br/>NVS + network + event loop"]
        CONN["example_connect<br/>Wi-Fi station association + IP"]
        CFG["wifi_csi_init<br/>AP BSSID + LLTF + CSI callback enable"]
        PING["wifi_ping_router_start<br/>gateway target; requested interval 10 ms"]
        STACK["lwIP + Wi-Fi driver + radio TX"]
        PHY["ESP32 radio RX / PHY<br/>training field থেকে channel estimate"]
        DRIVER["Wi-Fi driver<br/>wifi_csi_info_t"]
        CB["wifi_csi_rx_cb<br/>null check + AP MAC filter"]
        OUT["ets_printf<br/>metadata + quoted CSI array"]
    end

    subgraph HOST["PC: বর্তমান collector ও analysis"]
        USB["UART → CH340 USB serial → COM port<br/>current sdkconfig: 921600 baud"]
        PARSE["collect_csi.py / parse_csi<br/>CSI_DATA + 25-column CSV validation"]
        LABEL["User label + trial + elapsed_time<br/>nominal 60-second recording"]
        CSV["dataset/label/label_trial_NN.csv"]
        NB["plot_all_csi_dataset.ipynb<br/>validity handling + amplitude + plots"]
    end

    FUTURE["প্রস্তাবিত sensing layer<br/>features + model + independent evaluation"]

    INIT --> CONN
    CONN --> CFG
    CFG --> PING
    CONN <-->|"Wi-Fi connection / DHCP"| AP
    PING --> STACK
    STACK -->|"ICMP Echo Request over Wi-Fi"| AP
    AP -->|"Reply বহনকারী Wi-Fi signal"| ENV
    ENV --> PHY
    CFG -.->|"configure / enable"| DRIVER
    PHY --> DRIVER
    DRIVER --> CB
    CB -->|"accepted measurement"| OUT
    OUT --> USB
    USB --> PARSE
    PARSE --> LABEL
    LABEL --> CSV
    CSV --> NB
    NB -.-> FUTURE

    classDef planned fill:#fff3cd,stroke:#9a6700,stroke-dasharray:5 5;
    class FUTURE planned;
```

Solid data path বর্তমান implementation-এর কাজ দেখায়। শেষ dashed arrow ও হলুদ node ভবিষ্যতের sensing layer। CSI callback AP-এর অন্য উপযুক্ত received packet-এর measurement-ও নিতে পারে; diagram-এ প্রধান ping-driven traffic path দেখানো হয়েছে।

Router-এ CSI array বানানোর block নেই। সেটি ESP32 PHY/driver-এ তৈরি হয়। বর্তমান collector default `COM4` এবং `921600` baud; README-তে পূর্বের `COM3` ও `115200` আছে। Physical board-এর flashed configuration আলাদা হলে diagram-এর serial setting-ও সেই অনুযায়ী ধরতে হবে।

## ২. Initialization থেকে packet exchange: sequence diagram

```mermaid
sequenceDiagram
    autonumber
    participant APP as ESP32 app_main
    participant WIFI as Wi-Fi / PHY / lwIP
    participant AP as AP + gateway (home router)
    participant CB as wifi_csi_rx_cb
    participant PC as PC collector

    APP->>APP: NVS, network, event loop initialize
    APP->>WIFI: example_connect: start Wi-Fi station
    WIFI->>AP: Scan / authentication / association
    AP-->>WIFI: Association response
    WIFI->>AP: DHCP exchange
    AP-->>WIFI: Station IP + gateway
    WIFI-->>APP: Connection helper returns successfully
    APP->>WIFI: Get BSSID, configure LLTF CSI
    APP->>WIFI: Register callback, enable CSI
    APP->>WIFI: Start continuous ping to gateway

    loop Requested ping interval: 10 ms, actual timing varies
        WIFI->>AP: ICMP Echo Request over 802.11
        AP-->>WIFI: Echo Reply in Wi-Fi transmission
        Note over AP,WIFI: পরিবেশ training signal-এর amplitude / phase বদলায়
        WIFI->>WIFI: PHY estimates received channel
        WIFI->>CB: CSI buffer + RX metadata
        alt Source MAC matches saved AP BSSID
            CB->>PC: CSI_DATA row through UART / USB
            PC->>PC: Parse, attach label / trial, buffer row
        else Invalid info or other source MAC
            CB->>CB: Return without exporting row
        end
        WIFI->>WIFI: Decoded reply processed by lwIP / ping session
    end

    PC->>PC: At trial end, write buffered rows to CSV
    Note over WIFI,CB: CSI delivery ও IP reply processing আলাদা পথ, exact callback order নিশ্চিত নয়
```

Sequence-এ একটি সাধারণ successful exchange দেখানো হয়েছে। MAC filter ICMP-specific নয়; reply হারানো, ping timeout, অন্য eligible AP packet এবং serial bottleneck-এর কারণে request count ও recorded CSI row count আলাদা হতে পারে। Ping-result callback খালি; CSI আসে `wifi_csi_rx_cb` দিয়ে।

## ৩. Acquisition algorithm-এর flowchart

```mermaid
flowchart TD
    START["Wi-Fi connected; CSI enabled"] --> EVENT["Driver একটি CSI callback দেয়"]
    EVENT --> VALID{"info এবং buffer আছে?"}
    VALID -->|"না"| DROP["Return; row export নয়"]
    VALID -->|"হ্যাঁ"| MAC{"Source MAC = saved AP BSSID?"}
    MAC -->|"না"| DROP
    MAC -->|"হ্যাঁ"| META["RX metadata পড়া<br/>ESP32 target: compensation = 1.0"]
    META --> PRINT["Counter + metadata + len + first_word<br/>CSI integer array print"]
    PRINT --> COUNT["Printed-measurement counter বাড়ানো"]
    COUNT --> RETURN["Callback return"]
    RETURN -.->|"পরবর্তী callback"| EVENT
    DROP -.->|"পরবর্তী callback"| EVENT

    SERIAL["PC serial reader"] --> PREFIX{"CSI_DATA এবং 25 CSV field?"}
    PRINT --> SERIAL
    PREFIX -->|"না"| SKIP["Line বাদ দেওয়া"]
    PREFIX -->|"হ্যাঁ"| CONVERT{"Metadata ও array parse সফল?"}
    CONVERT -->|"না"| SKIP
    CONVERT -->|"হ্যাঁ"| BUFFER["Label + trial + elapsed_time<br/>row memory-তে রাখা"]
    BUFFER --> SAVE["Recording শেষে CSV লেখা"]
```

এই flowchart-এ amplitude calculation বা human detection নেই। Collector `first_word` flag ও raw values রেখে দেয়; invalid CSI বাদ দেওয়া analysis-এর কাজ।

## ৪. Dataset থেকে sensing: প্রস্তাবিত extension

```mermaid
flowchart LR
    RAW["বর্তমান raw CSV"] --> QC["Length / validity / format / timing check"]
    QC --> AMP["Valid tones থেকে amplitude<br/>phase হলে calibration"]
    AMP --> WINDOW["Time windows + features"]
    WINDOW --> SPLIT["Trial / session ভিত্তিক<br/>train-validation-test split"]
    SPLIT --> MODEL["Baseline threshold বা classifier"]
    MODEL --> EVAL["আলাদা motion / presence evaluation<br/>precision, recall, false alarm, latency"]
    EVAL --> RESULT["Validated sensing decision"]

    classDef planned fill:#fff3cd,stroke:#9a6700,stroke-dasharray:5 5;
    class QC,AMP,WINDOW,SPLIT,MODEL,EVAL,RESULT planned;
```

এটি প্রস্তাবিত সম্পূর্ণ detection workflow। বর্তমান notebook-এ validity handling ও amplitude visualization-এর কিছু অংশ আছে; এখানে দেখানো feature/model/evaluation pipeline এখনও implemented নয়। `low motion` মানেই empty room নয়—স্থির মানুষের presence আলাদাভাবে পরীক্ষা করতে হবে।

## Diagram-এর source

- [Local Espressif firmware](../esp-csi/examples/get-started/csi_recv_router/main/app_main.c): initialization, ping, callback ও export।
- [Collector](collect_csi.py): serial parsing ও trial CSV।
- [Notebook](plot_all_csi_dataset.ipynb): amplitude ও visualization।
- [ESP-IDF v5.5 CSI guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information): receiver measurement ও buffer representation।
- [ESP-IDF CSI API](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/network/esp_wifi.html#_CPPv422esp_wifi_set_csi_rx_cb13wifi_csi_cb_tPv): callback registration।
