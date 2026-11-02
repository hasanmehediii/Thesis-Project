# Ten one-minute trials at 82.5 cm

**Firmware 0.4.0:** flash both boards together and follow the
[upgrade/bench guide](FIRMWARE_0_4_0.md). The trial helper now rejects insufficient
coverage/continuity before requesting BPM or exporting copies. Add `--tx-port COM4`
for concurrent TX logs when both USB ports are available. Old recordings stay intact.

Live preflight on 2 November 2026 identified COM3 as RX (CSI_V1/STATS_V1,
921600 baud), and COM4 as TX (TX_V1, peer_active=true, 115200 baud).
A separate five-second diagnostic captured 398 valid CSI rows with no malformed
records. Port assignments can change after reconnecting the boards.

Keep both boards powered, close serial monitors, and keep the antenna separation
at 0.825 m. Record antenna heights/orientation, chest position, meter model, and
any movement in `--notes` or a lab notebook. A centered position is approximately
41.25 cm from each antenna along the link. Do not move the chair or sensors
between conditions. Let the boards run for at least 30 seconds before trial 1.

Open PowerShell:

```powershell
Set-Location 'D:\Human-Detection-with-WiFi\Experiment\Pulse-Fi'
```

Run each command separately when ready. Each gives you 30 seconds to settle or
move away, captures for 60 seconds, and stops automatically. There is no need to
start a TX command: the flashed TX firmware is already sending probes.

```powershell
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 1
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 2
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 3
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 4
.\.venv\Scripts\python.exe collection\run_trial.py --condition seated_still --trial 5
```

For seated trials, start your meter during the countdown and observe its BPM
during the capture. Stay still, breathe normally, and enter the actual displayed
number after capture ends. If your meter inflates a cuff or causes movement,
record that in the notes because it can affect CSI. A manually entered display
reading has unknown averaging/delay and is a trial-level reference, not a
synchronized per-beat or per-window label. If no reading was obtained, leave the
prompt blank; do not guess. Do not assign a seated BPM to an empty-link recording.

For controls, keep the setup fixed and move away from the space between sensors
during the countdown. Stay away until the minute ends. `empty_link` means no
person between the sensors; it does not claim the entire room was empty.

```powershell
.\.venv\Scripts\python.exe collection\run_trial.py --condition empty_link --trial 1
.\.venv\Scripts\python.exe collection\run_trial.py --condition empty_link --trial 2
.\.venv\Scripts\python.exe collection\run_trial.py --condition empty_link --trial 3
.\.venv\Scripts\python.exe collection\run_trial.py --condition empty_link --trial 4
.\.venv\Scripts\python.exe collection\run_trial.py --condition empty_link --trial 5
```

You may alternate seated and empty-link trials to reduce the effect of changes
over time. Run one trial at a time; each successful command prints its folder.

New files default to `data/raw/firmware_0_4_0_trials/`; the original baseline stays
under `data/raw/82_5cm_trials/`. The original `raw.csv`,
`session.json`, `serial.log`, and quality files remain intact. After the BPM prompt,
the helper creates a named copy such as `seated_still_trial01_78bpm.csv` and a
`manual_reference.json` sidecar. Controls get an `empty_link_trial01_no_person_between.csv`
copy. Keep the whole session folder for later analysis; original session metadata
remains unlabeled, and the manual trial reference is explicitly separate.

The helper also automatically copies the named CSV directly to `Experiment/Pulse-Fi/Data/`.
On Windows, `Data` and the existing `data` refer to the same folder. The copies sit
beside the `raw`, `processed`, and `windows` subfolders. Continue using the same
commands; no manual copy is needed. If a different recording already has the same
filename, the new copy includes its session ID to preserve both recordings.

`CSI=...` should increase during capture. Inspect `capture_summary.json` for
malformed records, sequence gaps, reboots, queue drops and observed rate. A
successful capture confirms data transport, not heartbeat measurement accuracy.
Ctrl+C safely stops capture; interrupted/failed trials are retained for diagnosis
and should be repeated with the same trial number (new unique folder).
