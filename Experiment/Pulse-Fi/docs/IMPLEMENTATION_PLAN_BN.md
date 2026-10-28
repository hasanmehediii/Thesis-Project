# Implementation roadmap

২৮ অক্টোবর ২০২৬: original TX/RX build ও first live 60 s acquisition bench pass। Session `20261028T145921Z_7f255f25`: 4,795 records, 79.95 Hz CSI, 80.00 Hz UDP, malformed/queue-drop delta 0। Data local `data/raw/`-এ; placement ও occupancy অজানা। Controlled experiment ও physiological validation বাকি। Guide: [RUN_EXPERIMENT_BN](RUN_EXPERIMENT_BN.md)।

## Stage 0: Architecture ও contracts — সম্পন্ন

- দুই paper-এর version আলাদা করা, মূল model diagram যাচাই।
- [Architecture/algorithm](ARCHITECTURE_BN.md), [evidence](PAPER_FACTS.md), [data contract](DATA_CONTRACT.md) তৈরি।
- Collection-only status ও null BPM label নির্ধারণ।
- নিজস্ব code policy, folder responsibilities এবং example settings লেখা।

## Stage 1: Original ESP32 firmware — প্রথম acquisition bench সম্পন্ন

[board_check](../esp32/board_check/README.md) application ESP-IDF v6.1 দিয়ে build হয়েছে; `.bin`, bootloader ও partition table তৈরি হয়েছে। এটি Wi-Fi/CSI চালু করে না। প্রথমে দুই board-এ flash করে serial output/MAC/reboot behavior পরীক্ষা করতে হবে। এরপর নিচের TX/RX কাজ।

**Implemented:** `esp32/transmitter/main/`, `esp32/receiver/main/`, `esp32/common/` এবং ESP-IDF build/config files। Build-only pass-কে Wi-Fi/CSI runtime pass বলা যাবে না।

1. Target `esp32`; দুই board-এর USB port, chip revision ও flash capacity শনাক্ত।
2. SDK `v6.1` নির্ধারিত। Board-check ও দুই CSI firmware build এবং একটি live acquisition bench সফল। Longer runs ও controlled experiments প্রয়োজন।
3. নিজের C code দিয়ে SoftAP TX, associated STA RX এবং timed UDP probes।
4. Fixed 2.4 GHz channel, 20 MHz bandwidth; power saving off; configuration metadata-তে লিখতে হবে। Channel 6 একটি starting choice, paper-এর prescribed channel নয়।
5. প্রথমে LLTF-only layout candidate। Received frame metadata ও byte layout দেখে stable mapping নির্ধারণ করতে হবে; `K=64` জোর করে বসানো যাবে না।
6. RX callback -> bounded copy queue -> serial task। Queue drop, oversized record, reconnect ও boot ID সংরক্ষণ।
7. Serial starting setting 921600 baud, 8N1; actual driver/cable reliability দেখে validate করতে হবে। অসফল হলে 460800-এ নামিয়ে record byte budget পরীক্ষা করতে হবে।

**Gate:** দুই firmware build/flash সফল; expected source-এর valid CSI পাওয়া; 60 s bench run-এ parseable records ও stable layout; reboot/reconnect ধরা পড়ে; callback/serial drop counters দৃশ্যমান। Actual rate measured হবে, nominal rate দিয়ে পূরণ করা হবে না।

## Stage 2: Collection ও plotting — এখনকার hardware milestone

**নিজস্ব modules:** serial collector, record validator, metadata writer, quality audit, plotting commands।

বর্তমান implementation raw amplitude/RSSI/selected-profile timing preview দেয়। Full subcarrier heatmap, PSD, filter comparisons ও advanced motion/quality gating এখনো বাকি। Raw-byte decoding ও collection audit আছে; signal-processing/windowing stage এখনো implement হয়নি।

- New session directory; existing raw file overwrite নয়।
- `raw.csv`, `session.json`, `capture_summary.json`, malformed-lines log এবং device stats।
- Collector যেন `Ctrl+C`-এ final flush/summary করে। Serial port busy/disconnect হলে পরিষ্কার status দেয়।
- Raw complex/amplitude trace, selected subcarriers, RSSI, interarrival histogram, CSI heatmap, spectrum।
- Spectral plot-এ observed frequency-কে confirmed BPM নামে দেখানো হবে না।

**প্রথম collection protocol — আমাদের design:**

| Session | Duration | উদ্দেশ্য |
|---|---|---|
| Bench/warm-up | 60 s | Boot, layout, timing, serial পরীক্ষা |
| Empty room | 120 s | Environmental/measurement baseline |
| Seated still | 300 s | Stable human-present amplitude traces |
| Ordinary small movement | 60 s | Motion contamination চিনতে শেখা |
| Seated still repeat | 300 s | Session-to-session repeatability |

শুরুতে TX-RX 1 m আলাদা এবং মানুষ মাঝখানে; TX-person ও person-RX distance আলাদা লিখব। Antenna orientation ও height মেপে লিখব; chest-height stand একটি starting choice। চেয়ার/board/USB cable স্থির রাখব, স্বাভাবিক শ্বাস চলবে। প্রতিটি deliberate movement event timestamp দিয়ে annotate করব। পরে 2 m এবং 3 m TX-RX separation পরীক্ষা করা যাবে।

**Provisional quality gate (আমাদের starting thresholds):** accepted profile-এ effective rate target-এর ±10%-এর মধ্যে; median interarrival interval ও p95 jitter রিপোর্ট; relative interarrival jitter p95 ≤5 ms; decoder parse success ≥99.9%; callback-to-writer queue loss ≤1%; unexplained layout change শূন্য। এগুলো pilot-এর পরে সংশোধনযোগ্য, paper-এর threshold নয়। Small-gap interpolation limit শুরুতে 50 ms; বড় gap-এ segment কাটব।

Queue loss-এর denominator হবে eligible CSI callbacks। UDP sequence gap দিয়ে probe loss মাপা সম্ভব হলে আলাদা report হবে; CSI callback sequence-কে TX packet sequence ধরে নেব না। Unmatched beacons/retries থাকলে callback rate 80-এর বেশি হতে পারে। PHY/profile যাচাই না করে rate gate pass ঘোষণা করা যাবে না।

**Gate:** raw capture replay করে plot বানানো যায়; summary থেকে timing/transport problems বোঝা যায়; session unlabeled হিসেবে সংরক্ষিত। Reference sensor ছাড়াই এই milestone সম্পন্ন করা সম্ভব।

## Stage 3: Preprocessing

Implement decoder, subcarrier profile/mask, timing segmentation, short-gap resampling, DC removal, SOS band-pass, smoothing, edge rejection, window builder ও normalization। সব output-এ raw session ID, config hash ও software revision রাখতে হবে।

অতিরিক্ত Hampel/wavelet/PCA/learned denoiser reference pipeline-এ মেশাব না। প্রয়োজন হলে একবারে একটি optional experiment হিসেবে তুলনা করব।

**Validation:** synthetic sinusoid, offset, noise, impulse, dropped timestamp এবং known byte layout দিয়ে meaningful numerical checks। Heart-band component থাকে, out-of-band component attenuate হয়, long gap/reboot পেরিয়ে window তৈরি হয় না। Filter response plot, before/after trace ও spectrum সংরক্ষণ। Synthetic signal পরীক্ষা physiological accuracy-এর প্রমাণ নয়।

**Gate:** একই raw data + একই config একই processed result দেয়; invalid bin ও time discontinuity নীরবে লুকায় না।

## Stage 4: Synchronized reference data

সময়সহ data export করতে পারে এমন reference device যুক্ত করতে হবে। Device model, update period, delay ও clock alignment যাচাই না হওয়া পর্যন্ত supervised training data তৈরি হবে না। Blank BPM, guessed constant BPM বা filtered CSI peak দিয়ে label পূরণ করব না।

একাধিক independent recording/day/person দরকার। একজনের data দিয়ে prototype করা যাবে; unseen-person performance দাবি করা যাবে না। Initial development target হিসেবে অন্তত তিনটি আলাদা recording session রাখা হবে; এটি research sufficiency দাবি নয়। Generalization evaluation-এর জন্য আরও participants এবং প্রতিটি split-এ independent groups লাগবে।

**Gate:** timestamped valid BPM readings, documented alignment, label coverage report, independent splits তৈরির মতো recordings।

## Stage 5: Model training ও evaluation

- Subject-held-out split সম্ভব হলে তা primary; নইলে session-held-out ও তার সীমা report। Split assignment windowing/filter fitting-এর আগে।
- Subject কম হলে fixed percentage জোর না করে leave-one-subject/session-out protocol। Intended 64/16/20 অনুপাত group counts অনুযায়ী approximate হতে পারে।
- নিজের model definition: two LSTM blocks ও regression head। Initial training hyperparameters [evidence table](PAPER_FACTS.md) থেকে; unspecified batch size/epoch cap/seed আলাদা config choices।
- Learning rate scheduler extended-paper detail হিসেবে tagged থাকবে। Hyperparameter selection কেবল validation set-এ।
- Constant training-median baseline, spectral baseline, LSTM তুলনা। Spectrum peak-এ band-এর noise-ও থাকতে পারে; candidate-এর quality rule দরকার।
- Metrics: MAE/RMSE in BPM, conventional MAPE error %, fraction with absolute error ≤1.5 BPM, bias এবং coverage। Subject/session/distance অনুযায়ী breakdown, seed variability এবং প্রয়োজনমতো group bootstrap interval।
- Window sizes, mask, filter causal/offline choice, smoothing on/off—প্রয়োজনমতো ablation। Test set দিয়ে tuning নয়।

**Gate:** untouched group test set; overlap audit; constant baseline-এর তুলনা; saved model ও preprocessing দিয়ে পুনরুৎপাদনযোগ্য output। Error ভালো না হলে তা report করে signal/labels/split পরীক্ষা করব।

## Stage 6: Offline replay এবং live output

প্রথমে saved capture replay করে `window_start/end`, estimated BPM, quality ও latency output। Reference থাকলে plot-এ true বনাম estimated BPM; না থাকলে error metric খালি।

পরে causal filters/streaming buffer আলাদা করে implement করে পুনরায় train/validate। Live output state: `warming_up`, `insufficient_data`, `motion_or_low_quality`, `ok`, `disconnected`। Bad signal-এ previous BPM-কে নতুন estimate হিসেবে দেখানো হবে না।

## Stage 7: Embedded deployment এবং extended tasks

Actual model storage, peak heap, stack, tensor arena, processing latency এবং dropped captures মাপার পরে MCU inference। শুধু published model size দেখে WROOM-32 support ঘোষণা নয়।

Breathing-rate এবং apnea কাজ আলাদা experiment/config/labels হবে। Extended architecture-তে একই pattern থাকলেও HR data থেকে apnea label আপনা-আপনি পাওয়া যায় না। প্রথম heart-rate collection pipeline stable হওয়ার পরে এই scope নেওয়া হবে।
