# Acquisition data contract, version 1

Status (2026-10-28): acquisition wire protocol/collector implemented and verified in one 60 s live transport capture. Controlled geometry, physiological validity and processed windows/ground-truth/prediction contracts remain unverified/planned.

## Session identity and clock domains

প্রতিটি recording-এর unique `session_id`; participant pseudonym, room ID ও distance metadata থাকবে। প্রতিবার firmware boot-এ নতুন `boot_id`। Reboot-এর আগে/পরে একই continuous signal বানানো যাবে না।

- `device_time_us`: receiver monotonic 64-bit microseconds, captured at callback entry; analysis-এর primary time axis।
- `rx_hw_timestamp_us`: driver-provided receive timestamp, raw value; width/wrap behavior firmware metadata-তে লেখা থাকবে।
- `host_monotonic_ns`: serial record laptop-এ পৌঁছানোর সময়; USB batching-এর কারণে CSI sampling time-এর বিকল্প নয়।
- `host_utc`: ISO 8601 UTC time; মানুষের জন্য local zone `Asia/Dhaka` metadata-তে থাকবে।
- Reference sensor-এর clock আলাদা। Offset/drift/delay mapping ও uncertainty explicit alignment file-এ থাকবে। কোনো sensor না থাকলে alignment/labels null।

## Session directory

```text
data/raw/<session_id>/
  session.json
  raw.csv
  device_stats.csv
  capture_summary.json
  malformed_lines.log
  events.csv                 optional deliberate movement annotations
  ground_truth.csv           only when actual reference samples exist
```

## raw.csv fields

| Field | Type / meaning |
|---|---|
| schema_version | integer, initially 1 |
| session_id | unique string assigned by collector |
| boot_id | firmware boot identity |
| rx_callback_seq | monotonic eligible callback counter within boot, assigned before enqueue; a gap may show a queue/serial loss |
| device_time_us | unsigned 64-bit receiver monotonic timestamp |
| rx_hw_timestamp_us | raw driver RX timestamp |
| host_monotonic_ns, host_utc | host arrival times |
| source_mac | measured source MAC, canonical hex |
| channel, secondary_channel | RX metadata |
| bandwidth_mhz, sig_mode, mcs, stbc | measured PHY/profile information when exposed; unavailable fields explicitly null |
| rssi_dbm, noise_floor_dbm | radio metadata, unavailable values null |
| csi_len_bytes | exact number of signed CSI bytes |
| first_word_invalid | boolean; invalidity retained, never hidden |
| frame_type | 0 management, 1 control, 2 data, 3 reserved; -1 if header unavailable |
| csi_i8_json | quoted CSV field containing a JSON list of signed integers -128..127 |

`csi_i8_json`-এর length অবশ্যই `csi_len_bytes`-এর সমান। Scientific parser `eval()` ব্যবহার করবে না। Raw byte order `imaginary,real` pairs; LTF blocks-এর offset/mapping আলাদা profile file-এ সংজ্ঞায়িত হবে। Null/invalid coefficient mask রাখা হবে; zero filling করে valid signal বলা যাবে না।

`tx_probe_seq` raw CSI row-এর required field নয়। CSI callback ও UDP payload-এর one-to-one association নিশ্চিত না হলে সেই sequence যোগ করা যাবে না। আলাদা UDP stats থেকে probe delivery estimate হতে পারে; সেটিকে CSI record loss বলা যাবে না। AP beacons/retries-ও CSI callback দিতে পারে; source MAC একাই UDP probe শনাক্ত করে না।

## Serial records

নিজস্ব versioned newline-delimited records থাকবে; `CSI_V1`, `STATS_V1`, `BOOT_V1` prefix দিয়ে collector আলাদা করবে। Baud হবে example config অনুযায়ী। Raw line integrity, field-count ও byte-count যাচাই হবে। Firmware-এর human-readable boot/debug text data row হবে না; diagnostic log-এ যাবে।

Implemented CSI wire line has exactly 18 comma-separated fields:

```text
CSI_V1,boot_id,rx_callback_seq,device_time_us,rx_hw_timestamp_us,source_mac,channel,secondary_channel,bandwidth_mhz,sig_mode,mcs,stbc,rssi_dbm,noise_floor_dbm,csi_len_bytes,first_word_invalid,frame_type,csi_hex
```

`csi_hex` raw byte-এর দুই hex character করে বহন করে; `csi_len_bytes * 2` characters অবশ্যই থাকতে হবে। Host parser signed int8-এ convert করে CSV-এর `csi_i8_json` column-এ JSON list লেখে। কোনো byte বাদ দেওয়া হয় না। CSI raw payload-এ commas নেই; host-side `csv` writer JSON column-এর quoting সামলায়। BOOT/STATS records prefix-এর পরে JSON object বহন করে। Original wire bytes `serial.log`-এও থাকে।

Source filter associated AP-এর BSSID ব্যবহার করে। Frame header থাকলে frame class log হয়; unavailable হলে -1। Beacon/retry capture থাকতে পারে; packet-to-CSI one-to-one linkage এই version-এ implement হয়নি।

Worst-case line size বাস্তবে মাপতে হবে। 8N1 serial-এ approximate capacity `baud/10` bytes/s; 921600 baud-এ প্রায় 92,160 bytes/s। Headroom রাখতে `max_record_bytes × observed_records_per_second` তার 70%-এর নিচে initial target। Full multi-LTF dump বড় হলে binary transport বা reduced LTF profile বিবেচনা করব; silently data truncate করব না।

## device_stats.csv

Boot ID ও device time-সহ cumulative counters: callbacks seen, source-rejected callbacks, eligible callbacks, enqueued records, queue-full drops, oversized rejects, records written, UDP probes received এবং reconnect count। Counter definitions mutually clear হতে হবে; source rejection এবং queue loss এক denominator-এ মেশানো যাবে না।

Current stats CSV columns `host_utc,record_json`; JSON object-এ device counters থাকে। `oversized` counter-এ zero/odd length-ও অন্তর্ভুক্ত; অর্থাৎ এটি সব invalid-length rejects। Counters boot থেকে cumulative, captured interval-এর exact deltas নয়।

## ground_truth.csv, when available

Fields: `session_id,reference_time,reference_clock,heart_rate_bpm,quality_flag,device_model`। Optional `host_monotonic_ns` থাকবে যদি collector reference stream-ও নেয়। Clock mapping ছাড়া শুধু দুই CSV পাশাপাশি থাকলেই synchronized বলা যাবে না।

Absent sensor: file তৈরি না করলেও চলে; session manifest-এ `reference_available=false`, `label_status=unlabeled` থাকবে। Unlabeled কোনো row-এর BPM=0 লেখা যাবে না।

## Processed data and windows

Processed array-এর সঙ্গে time vector, fixed bin IDs, valid mask, interpolation mask, segment IDs, filter profile, edge exclusions ও source checksum থাকবে। প্রথম implementation NumPy arrays/NPZ-এ save করতে পারে; format final করার সময় contract update করতে হবে।

Window manifest-এর minimum fields:

```text
window_id, session_id, subject_id, boot_id, segment_id, split,
start_device_us, end_device_us, sample_rate_hz, n_samples,
subcarrier_profile_id, n_features, preprocessing_hash,
label_bpm_or_null, label_coverage, signal_quality, rejection_reason
```

Window ends half-open: `[start,end)`। Test/validation/train raw intervals-এর intersection শূন্য হতে হবে। এক subject-এর সব session subject-held-out evaluation-এ একই split-এ থাকবে। Same-session chronological fallback হলে guard gap কমপক্ষে window duration + filter edge support; full-session noncausal filtering করে পরে split নয়।

## Predictions and reports

Fields: `window_id,window_end_device_us,estimated_bpm_or_null,status,model_id,preprocessing_hash,latency_ms`। Untrained model বা insufficient quality হলে numeric BPM null। Latency-তে sampling-window duration ও compute time আলাদাভাবে report করব।

`capture_summary.json`-এ observed rate, median/p95 interarrival, gap count/max gap, malformed rows, length/profile distribution, queue drops ও hardware/host timing disagreement থাকবে। Label/model না থাকলে prediction accuracy report তৈরি হবে না।
