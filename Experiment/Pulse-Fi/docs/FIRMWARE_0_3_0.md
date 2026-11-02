# Pulse-Fi firmware 0.3.0: timing and diagnostics

**Historical guide:** superseded by [firmware/collector 0.4.0](FIRMWARE_0_4_0.md).
Use that paired upgrade for new recordings; it adds a new CSI serial format.

The update targets scheduling/transport weaknesses. Both projects have been
cross-built for ESP32-WROOM-32. They have **not been flashed or measured on
hardware**; improved CSI continuity or heartbeat sensitivity still needs a bench
comparison. The existing ten-trial dataset remains unchanged as the baseline.

## Changes

- TX serial reporting and HELLO reception run in separate tasks. The priority-8
  probe task sends with `MSG_DONTWAIT` and does not wait for UART output.
- Fixed timer deadlines prevent catch-up packet bursts. Missed deadlines,
  nonblocking-send errors, maximum lateness and successful-send gaps are reported.
- RX sends HELLO independently of the blocking receive loop. Network-generation
  tracking reopens sockets even after a rapid disconnect/reconnect cycle.
- Fixed 128-byte probes carry TX boot ID, sequence, send-call timestamp and
  scheduled deadline. RX reports UDP sequence gaps, duplicates, reordering and
  TX restarts separately from CSI records.
- RX reports CSI callback gaps, last CSI/UDP age and UART write errors. It flags
  `csi_stalled` after 2 s without CSI while UDP remains recent, without silently
  resetting CSI or hiding a discontinuity.
- App tasks use core 1 on the current dual-core configuration; Wi-Fi uses core 0.
  CSI callbacks still only copy bytes/metadata into a queue.
- **Pulse-Fi experiment** in `idf.py menuconfig` exposes channel and probe rate.
  Set both boards identically. Defaults remain channel 6, 20 MHz, 80 Hz,
  LLTF-only and automatic scaling for a controlled baseline comparison.

No MCS/gain/AMPDU/filter change is claimed to improve physiology without an A/B
measurement. `sendto()` success means socket acceptance, not RF acknowledgement.

## Compatibility and counters

**Flash both boards to 0.3.0.** V2 HELLO/control is incompatible with 0.2.1.
Control uses UDP **5501** and data uses **5500**. RX HELLO has its own socket;
TX explicitly targets RX port 5500. Each probe is zero-padded ASCII:

```text
PULSEFI_PROBE_V2,<tx_boot_hex8>,<uint32_sequence>,<send_call_us>,<scheduled_us>\0...
```

The `CSI_V1` wire/CSV schema stays compatible with the notebooks. RX `STATS_V1`
has extra fields; TX emits `TX_STATS_V1` JSON. RX serial is 921600 baud and TX
115200. Counters/maxima are cumulative since boot. Host gate decisions use
first-to-last captured counter deltas; events outside those snapshots are not
fully covered. UDP gaps are not an exact CSI-loss count or a packet/CSI match.
TX/RX clocks and reference-meter timing remain independent.

## Build on this machine

From `Experiment/Pulse-Fi`:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\esp32\build_local.ps1 -Project both
```

The helper uses the installed SDK at `D:\esp\v6.1\esp-idf` and versioned tools
at `D:\Espressif\tools`, overridable via `-IdfPath`/`-ToolsPath`. It adjusts only
the process environment, disables ccache, and does not change global Git or
PowerShell configuration. With an activated ESP-IDF 6.1 terminal, ordinary
`idf.py build` in each firmware directory also works.

## Upload when ready

Last verified ports: **COM4 TX / COM3 RX**; recheck after reconnecting USB. Close
serial monitors and collectors. In an activated ESP-IDF 6.1 terminal:

```powershell
$pulseRoot = 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
idf.py -C "$pulseRoot\esp32\transmitter" -p COM4 -b 115200 flash
# Continue only after TX upload succeeds.
idf.py -C "$pulseRoot\esp32\receiver" -p COM3 -b 115200 flash
```

Upload replaces each board's application; no erase-flash step is required.
Allow 30 s for association/warmup. Verify 0.3.0 in boot/periodic device records;
local source hashes alone do not identify what is running on a board.

## Validate before new experimental recordings

Keep placement/distance fixed. Start an unlabeled bench with both serial logs:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
.\.venv\Scripts\python.exe collection\capture.py --port COM3 --tx-port COM4 --duration 60 --condition bench --distance 0.825 --require-quality --output data\raw\firmware_0_3_0_bench
```

RX files are saved alongside `tx_serial.log` and `tx_stats.csv`, with host UTC
arrival times. Port opening avoids deliberate reset-line toggles. A missing/busy
requested TX port fails explicitly. Progress shows the longest same-profile
continuous segment. The provisional transport gate checks:

- One RX boot, >=95% requested-time coverage, and a >=40 s segment at <=50 ms gaps.
- Clean parsing/sequence ordering, no observed CSI stall, and no captured
  drop/reconnect/serial-error/TX-restart counter increments.
- If TX logging is requested: TX snapshots, one boot, and no captured send-error
  or skipped-deadline increments.

This gate tests transport, not heartbeat validity. Exit **0** means the required
gate passed; **2** means capture error/zero CSI; **3** means quality rejection.
All diagnostic files survive rejection. Without `--require-quality`, basic
`capture.py` can retain low-quality nonzero data with a REVIEW message for debugging.

`run_trial.py` now requires quality before asking BPM or copying a named CSV:

```powershell
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 1 --tx-port COM4 --output data\raw\firmware_0_3_0_trials
```

This separate output root keeps new experiments distinct from the original ten
selected trials. Named copies still go into `Data/` with collision-safe names.
The original `dataset_manifest.json` continues to select the baseline recordings.

If quality fails, inspect RX and TX counters and repeat only after resolving the
problem. Compare old/new firmware with the same geometry/channel/rate. Later
test channels 1/6/11 one at a time, rebuilding/uploading both boards per setting.

## Provenance and tests

Vendored `esp-csi/` retains its upstream license and provenance. Pulse-Fi remains
original application code; it was not replaced with an Espressif example. Task
separation follows [official ESP Timer guidance](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32/api-reference/system/esp_timer.html).

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s collection -p 'test_*.py' -v
```

Checks exercise parsing, continuity/coverage rejection, delta accounting,
diagnostic bytes, port-failure cleanup and failed-trial handling. Hardware
delivery and heartbeat sensitivity require the next bench experiment.
