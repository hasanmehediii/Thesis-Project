"""Run one 60-second trial at 82.5 cm, then record an optional manual BPM reference."""
import argparse
import filecmp
import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import capture


def copy_trial_csv(export, copy_root):
    """Copy a named CSV to the convenient data folder without replacing a trial."""
    copy_root.mkdir(parents=True, exist_ok=True)
    destination = copy_root / export.name
    if destination.exists():
        if filecmp.cmp(export, destination, shallow=False):
            return destination
        destination = copy_root / f"{export.stem}__{export.parent.name}{export.suffix}"
        if destination.exists() and filecmp.cmp(export, destination, shallow=False):
            return destination
    with export.open("rb") as source, destination.open("xb") as target:
        shutil.copyfileobj(source, target)
    return destination


def save_reference(session, condition, trial, bpm):
    """Keep canonical raw data intact; export a descriptively named copy."""
    reference = {
        "schema_version": 1,
        "session_id": session.name,
        "condition": condition,
        "trial_number": trial,
        "tx_rx_distance_m": 0.825,
        "heart_rate_bpm": bpm,
        "reference_type": "manual_display_reading" if bpm is not None else None,
        "label_status": "manual_trial_reference_not_synchronized" if bpm is not None else "unlabeled",
        "reference_entry_utc": datetime.now(timezone.utc).isoformat(),
        "reference_measurement_time_utc": None,
        "reference_device_model": None,
        "note": "A displayed BPM is a trial-level reference; measurement time and sensor delay are unknown. "
                "The original session.json and raw.csv remain unchanged.",
    }
    suffix = f"{bpm:g}bpm" if bpm is not None else "unlabeled"
    if condition == "empty_link":
        suffix = "no_person_between"
    export = session / f"{condition}_trial{trial:02d}_{suffix}.csv"
    shutil.copyfile(session / "raw.csv", export)
    reference["named_csv"] = export.name
    (session / "manual_reference.json").write_text(json.dumps(reference, indent=2), encoding="utf-8")
    return export


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=["seated_still", "empty_link"], required=True)
    parser.add_argument("--trial", type=int, choices=range(1, 6), required=True)
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--tx-port", help="Optional TX diagnostic port, e.g. COM4; quality gate expects firmware 0.4.0")
    parser.add_argument("--countdown", type=int, choices=range(0, 301), default=30, metavar="SECONDS",
                        help="Seconds to settle or leave the sensing area (default: 30)")
    parser.add_argument("--notes", default="")
    parser.add_argument("--output", type=Path, default=capture.ROOT / "data/raw/firmware_0_4_0_trials")
    parser.add_argument("--copy-to", type=Path, default=capture.ROOT / "Data",
                        help="Also copy the named CSV here (default: Pulse-Fi/Data)")
    args = parser.parse_args(argv)
    if args.tx_port and args.tx_port.casefold() == args.port.casefold():
        parser.error("RX and TX diagnostic ports must be different")
    print(f"Trial {args.trial}/5: {args.condition}; distance 0.825 m; receiver {args.port}.", flush=True)
    print("Keep both ESP32s powered and close serial monitors.", flush=True)
    if args.condition == "seated_still":
        print("Sit between the sensors, start your reference meter, then stay still and breathe normally.", flush=True)
        print("Note any cuff inflation or movement. Enter the displayed BPM AFTER capture ends.", flush=True)
    else:
        print("Move away from the link; keep the chair, boards and cables in place. No BPM label is needed.", flush=True)
    try:
        for remaining in range(args.countdown, 0, -1):
            if remaining % 5 == 0 or remaining <= 3:
                print(f"Capture starts in {remaining}s...", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        print("Cancelled before capture; no trial recorded.")
        return 130

    # A unique parent prevents a retry from overwriting an earlier trial.
    attempt = args.output / f"{args.condition}_trial{args.trial:02d}_{uuid.uuid4().hex[:8]}"
    result = capture.capture(SimpleNamespace(
        output=attempt, port=args.port, baud=921600, duration=60,
        tx_port=args.tx_port, require_quality=True, min_continuous=40.,
        condition=args.condition, subject="P01" if args.condition == "seated_still" else None,
        distance=0.825,
        notes=f"trial={args.trial}/5; TX_diagnostic_port={args.tx_port or 'not_recorded'}; RX={args.port}; "
              "TX-RX separation=82.5 cm; posture/location manually arranged; " + args.notes,
    ))
    session = next(attempt.iterdir())
    summary = json.loads((session / "capture_summary.json").read_text(encoding="utf-8"))
    if result or summary["stop_reason"] != "duration_complete":
        print(f"Trial needs review: {session}. Capture was interrupted, failed, or did not pass transport quality. Review capture_summary.json before repeating.")
        return result or 2

    print("60-second capture finished. You can move now.", flush=True)
    bpm = None
    if args.condition == "seated_still":
        while True:
            try:
                entry = input("BPM actually displayed by your meter during this trial (Enter to leave unlabeled): ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nKeeping this recording unlabeled.")
                break
            if not entry:
                break
            try:
                bpm = capture.positive(entry)
                break
            except (argparse.ArgumentTypeError, ValueError):
                print("Enter a positive number, such as 78, or press Enter to skip.")
    export = save_reference(session, args.condition, args.trial, bpm)
    print(f"Named CSV: {export}")
    try:
        copied = copy_trial_csv(export, args.copy_to)
    except OSError as error:
        print(f"Extra CSV copy failed: {error}. Your original recording is safe at {session}.")
        return 2
    print(f"Extra CSV copy: {copied}")
    print(f"Original data, timing, quality summary and reference notes: {session}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
