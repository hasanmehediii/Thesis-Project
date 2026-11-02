# Pulse-Fi acquisition firmware 0.4.0 — 3 November 2026

This is the current firmware/collector pair. Both ESP32 builds and automated
checks pass. **No board has been flashed and RF/heartbeat improvement is not yet
measured.** Preserve the original ten trials as the 0.2.1 baseline.

## Problems addressed

| Previous problem | Change | What remains to verify |
|---|---|---|
| UDP advanced while CSI callbacks stopped | Disable 802.11b rates with `esp_wifi_config_11b_rate(ifx, true)` before Wi-Fi start on both boards | 11b fallback is a plausible explanation, not a retrospectively proven cause |
| Mixed legacy/HT packet profiles | Default to supported BG mask plus disabled 11b: legacy OFDM-only, 20 MHz, LLTF-only | Confirm observed `sig_mode=0`, length 128 and stable measurement coverage |
| Probe clustering/gaps | Disable A-MPDU by default; retain separate TX tasks, absolute deadlines and nonblocking sends | CSMA/backoff/interference can still create RF gaps |
| CSI still stops despite recent UDP | A management task reapplies CSI configuration after a 2 s measurement stall; maximum three retries per connection with 5 s spacing | Confirm recovery effectiveness on hardware |
| Recovery could join unrelated signal segments | Every CSI reinitialization increments an acquisition epoch carried in every `CSI_V2` row; transitions emit `EVENT_V1` | Any captured epoch transition is rejected by trial quality checks |
| Beacons or invalid layouts could mask a measurement stall | Health advances only for unaggregated 128-byte OFDM/HT20 data-frame CSI; other valid raw records remain preserved | Slot-to-physical-subcarrier calibration is still pending |
| Reconnect/IP races | Ready flags gate HELLO until UDP is bound and CSI is configured; socket setup tolerates connection changes; unchanged DHCP renewals do not reinitialize CSI | Reconnect behavior needs an induced-disconnect bench |
| Partial USB reads could be counted as corrupt records | Bounded line assembly for RX and TX preserves frames spanning multiple reads | Hardware cable/driver faults remain possible |
| A long file could still have sparse CSI | Gate checks measurement-profile coverage, >=90% nominal rate, one known epoch, firmware/counter evidence and continuity | Transport acceptance is not heartbeat validity |

The default is **80 probes/s**, channel **6**, 20 MHz, legacy OFDM, LLTF-only,
automatic CSI scaling, disabled modem sleep and disabled aggregation. No
filtering, normalization, invented samples or BPM estimation runs in the CSI
callback. Full signed CSI bytes and invalid-word metadata reach the laptop.

The supported mask plus the 11b-disable API matters: setting a bare g/n mask
previously caused a reboot loop. This update follows Espressif's documented
[protocol-mode combinations](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-guides/wifi.html#wi-fi-protocol-mode)
and [11b-rate API](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32/api-reference/network/esp_wifi.html).
The old logs do not include the PHY of packets that produced no CSI, so they
cannot establish whether rate fallback caused those missing callbacks.

## Recovery preserves experimental boundaries

CSI is initialized after association. Measurement stalls can trigger bounded
reinitialization from an application task, never from the Wi-Fi callback.
Configuration errors and attempt counts are reported. Failed configuration
does not create a reboot loop or declare CSI ready. Recovery can be disabled
for A/B testing in **Pulse-Fi experiment** under `idf.py menuconfig`.

A recovery is not permission to concatenate data. Each queued CSI record stores
its epoch at capture time; older queued rows retain their original epoch. The
writer emits an epoch event immediately before the first row of a new epoch.
The collector rejects transitions/captured recovery counters before asking BPM
or exporting a successful-trial copy. The preprocessing loader also refuses
to combine acquisition epochs.

## Wire/CSV compatibility

- UDP control/data remain V2 on ports 5501/5500 with 128-byte probes. Both boards
  should run 0.4.0 for the validated configuration and diagnostic contract.
- RX serial now emits `CSI_V2`; the collector accepts both `CSI_V1` and `CSI_V2`.
- CSV adds `acquisition_epoch`, `phy_rate` and `aggregation`. Old V1 rows leave
  these missing; old raw files are not rewritten. `phy_rate` is the SDK encoding
  for non-HT packets, **not a number of Mbps**.
- `device_events.csv` stores epoch events; RX/TX original bytes remain in their
  serial logs. First/last counter snapshots and quality decisions are retained.
- Source and hardware receive timestamps remain available. TX/RX/reference
  clocks are independent; UDP sequence gaps are not exact CSI-loss counts.

The processing loader now selects a single dominant eligible OFDM or HT20
profile, supports channels other than 6, and excludes other profiles. Existing
HT20 baseline trials still select their original samples. Historical notebooks
03/04 describe the original baseline; do not silently mix firmware versions as
one experiment or assign controls zero BPM.

## Build and flash

From `Experiment/Pulse-Fi`, using this machine's installed ESP-IDF 6.1 tools:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\esp32\build_local.ps1 -Project both
```

The build also evaluates ten static assertions against the exact shared C logic
used for probe parsing, deadlines, sequence wrap/reorder, measurement profiles
and bounded recovery. These are compiler-evaluated algorithm checks, not a
simulation of the Wi-Fi driver.

When ready to upload, close all serial monitors/collectors and activate the
existing ESP-IDF 6.1 terminal. Last verified ports were **COM4 TX / COM3 RX**;
recheck if cables have been reconnected. Run each command separately:

```powershell
$env:PYTHONUTF8 = '1'
. 'C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1'
$pulseRoot = 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
idf.py -C "$pulseRoot\esp32\transmitter" -p COM4 -b 115200 flash
# After TX flash succeeds:
idf.py -C "$pulseRoot\esp32\receiver" -p COM3 -b 115200 flash
```

No erase-flash is required. Allow 30 s warmup; verify firmware `0.4.0` in periodic
stats. The collector's required-quality mode rejects an old/unknown firmware
version. Local source hashes alone do not prove which firmware is running.

The previous 0.3.0 sources/configs/app binaries were backed up locally under
`.local-backups/pulsefi_0_3_0_before_0_4_0_20261103/` before changes.

## First post-upload bench

Keep antenna separation at 0.825 m and the geometry unchanged. Record diagnostics
before collecting another heart-rate dataset:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
.\.venv\Scripts\python.exe collection\capture.py --port COM3 --tx-port COM4 --duration 60 --condition bench --distance 0.825 --require-quality --output data\raw\firmware_0_4_0_bench
```

Review a full measurement span, approximately 80 eligible records/s, at least
40 s of one continuous profile with gaps <=50 ms, one acquisition epoch, and no
new recovery/reconnect/drop/error counters. These are provisional engineering
thresholds. Counter deltas cover the first-to-last captured snapshots, not every
event before/after those snapshots. A successful `sendto()` is not an RF ACK.

Exit 0 with required quality means transport passed; exit 2 is capture failure
or no CSI; exit 3 is quality rejection. All raw diagnostics survive rejection.
For debugging an older board, omit `--require-quality`; V1 data can still be saved
with a REVIEW result. A recovered/fragmented trial must not be presented as a
validated one-minute physiological recording.

After the bench passes, the usual trial helper supports both-port diagnostics:

```powershell
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 1 --tx-port COM4
```

New trial folders default to `data/raw/firmware_0_4_0_trials/`; CSV copies still
go to `Data/` with collision-safe names. The original dataset manifest and
baseline recordings remain unchanged. Collect both seated and empty-link
conditions again under the new firmware before comparing physiological features.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s collection -p 'test_*.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s preprocessing -p 'test_*.py' -v
```

Coverage includes healthy full-minute V2 replay, missing CSI, split reads,
malformed metadata, epoch changes without a timestamp gap, insufficient sampling,
missing counters, port cleanup, OFDM/HT profile separation and old-data support.
Hardware continuity and heart-rate performance remain pending real captures.
