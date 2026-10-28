"""Capture our receiver firmware into an immutable, unlabeled session directory."""
import argparse
import csv
import hashlib
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from protocol import CSV_FIELDS, QualityAudit, parse_csi, parse_device_json

ROOT = Path(__file__).resolve().parents[1]


def positive(value):
    number = float(value)
    if not 0 < number < float("inf"):
        raise argparse.ArgumentTypeError("must be a finite positive number")
    return number


def capture(args):
    try:
        import serial
    except ImportError:
        raise SystemExit("pyserial missing. Run: python -m pip install pyserial") from None
    session_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8]
    destination = args.output / session_id
    destination.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": 1, "session_id": session_id,
        "start_utc": datetime.now(timezone.utc).isoformat(), "local_timezone": "Asia/Dhaka",
        "condition": args.condition, "subject_id": args.subject,
        "tx_rx_distance_m": args.distance, "distance_definition": "antenna_to_antenna_tx_rx",
        "reference_available": False, "label_status": "unlabeled",
        "port": args.port, "baud": args.baud, "requested_duration_seconds": args.duration,
        "expected_firmware": "0.2.1", "device_boot_records": [],
        "notes": args.notes, "local_source_sha256": {},
    }
    for relative in ("esp32/common/pulsefi_config.h", "esp32/transmitter/main/transmitter_main.c",
                     "esp32/receiver/main/receiver_main.c", "collection/protocol.py", "collection/capture.py"):
        manifest["local_source_sha256"][relative] = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
    metadata_path = destination / "session.json"
    metadata_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    audit = QualityAudit()
    malformed = 0
    diagnostics = 0
    stats_rows = 0
    reason = "duration_complete"
    error_message = None
    started = time.monotonic()
    port = serial.Serial(port=None, baudrate=args.baud, timeout=.25)
    port.port, port.dtr, port.rts = args.port, False, False
    print(f"Session directory: {destination}", flush=True)
    try:
        with (destination / "raw.csv").open("x", newline="", encoding="utf-8") as raw_file, \
             (destination / "device_stats.csv").open("x", newline="", encoding="utf-8") as stats_file, \
             (destination / "serial.log").open("xb") as wire_log, \
             (destination / "malformed_lines.log").open("x", encoding="utf-8") as bad_log:
            writer = csv.DictWriter(raw_file, fieldnames=CSV_FIELDS)
            writer.writeheader()
            stats_writer = csv.writer(stats_file)
            stats_writer.writerow(["host_utc", "record_json"])
            port.open()
            print("Capturing RX at 921600 baud; close other serial monitors. Ctrl+C stops safely.", flush=True)
            report_time = started
            while time.monotonic() - started < args.duration:
                wire = port.read_until(b"\n", size=4096)
                host_time = time.monotonic_ns()
                host_utc = datetime.now(timezone.utc).isoformat()
                if wire:
                    wire_log.write(wire)
                    text = wire.decode("utf-8", errors="replace").strip()
                    try:
                        if text.startswith("CSI_V1"):
                            if not wire.endswith(b"\n"):
                                raise ValueError("incomplete CSI line")
                            row = parse_csi(text)
                            row.update(session_id=session_id, host_monotonic_ns=host_time, host_utc=host_utc)
                            writer.writerow(row)
                            audit.add(row)
                        elif text.startswith("STATS_V1 "):
                            stats = parse_device_json(text, "STATS_V1 ")
                            if not isinstance(stats.get("boot_id"), str):
                                raise ValueError("stats boot ID missing")
                            audit.latest_stats[stats["boot_id"]] = stats
                            stats_writer.writerow([host_utc, json.dumps(stats)])
                            stats_rows += 1
                        elif text.startswith("BOOT_V1 "):
                            manifest["device_boot_records"].append(parse_device_json(text, "BOOT_V1 "))
                        else:
                            diagnostics += 1
                    except (ValueError, TypeError) as error:
                        malformed += 1
                        bad_log.write(f"{host_utc} {error}: {text}\n")
                now = time.monotonic()
                if now - report_time >= 5:
                    print(f"{now-started:.0f}s: CSI={audit.count}, stats={stats_rows}, malformed={malformed}", flush=True)
                    raw_file.flush()
                    stats_file.flush()
                    wire_log.flush()
                    report_time = now
    except KeyboardInterrupt:
        reason = "user_stopped"
    except (serial.SerialException, OSError) as error:
        reason, error_message = "capture_error", str(error)
    finally:
        port.close()
        elapsed = time.monotonic() - started
        manifest.update(end_utc=datetime.now(timezone.utc).isoformat(), stop_reason=reason)
        metadata_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = audit.summary()
        summary.update(elapsed_seconds=elapsed, malformed_records=malformed,
                       diagnostic_lines=diagnostics, stats_records=stats_rows,
                       stop_reason=reason, error=error_message, label_status="unlabeled")
        (destination / "capture_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved {audit.count} CSI rows. Summary: {destination / 'capture_summary.json'}")
    if error_message:
        print(error_message, file=sys.stderr)
    if audit.count == 0:
        print("No CSI. Verify RX firmware/port/921600 baud, TX power, Wi-Fi association and device counters.", file=sys.stderr)
    return 2 if error_message or audit.count == 0 else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, default=921600, choices=[921600])
    parser.add_argument("--duration", type=positive, default=60)
    parser.add_argument("--condition", choices=["bench", "empty_room", "seated_still", "movement"], required=True)
    parser.add_argument("--subject", default=None)
    parser.add_argument("--distance", type=positive, default=1)
    parser.add_argument("--notes", default="")
    parser.add_argument("--output", type=Path, default=ROOT / "data/raw")
    return capture(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
