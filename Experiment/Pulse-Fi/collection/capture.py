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

from protocol import CSV_FIELDS, LineAssembler, QualityAudit, assess_quality, parse_csi, parse_device_json
from tx_monitor import TxMonitor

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
        "expected_firmware": "0.4.0", "device_boot_records": [],
        "csv_columns_version": 2, "supported_wire_formats": ["CSI_V1", "CSI_V2"],
        "tx_diagnostic_port": getattr(args, "tx_port", None),
        "notes": args.notes, "local_source_sha256": {},
    }
    for relative in ("esp32/common/pulsefi_config.h", "esp32/transmitter/main/transmitter_main.c",
                     "esp32/receiver/main/receiver_main.c", "esp32/common/pulsefi_acquisition.h",
                     "esp32/common/Kconfig.projbuild", "collection/protocol.py", "collection/capture.py", "collection/tx_monitor.py"):
        manifest["local_source_sha256"][relative] = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
    metadata_path = destination / "session.json"
    metadata_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    audit = QualityAudit()
    malformed = 0
    diagnostics = 0
    stats_rows = 0
    event_rows = 0
    framer = LineAssembler()
    reason = "duration_complete"
    error_message = None
    started = time.monotonic()
    port = serial.Serial(port=None, baudrate=args.baud, timeout=.25)
    port.port, port.dtr, port.rts = args.port, False, False
    tx = TxMonitor(args.tx_port, destination) if getattr(args, "tx_port", None) else None
    print(f"Session directory: {destination}", flush=True)
    try:
        with (destination / "raw.csv").open("x", newline="", encoding="utf-8") as raw_file, \
             (destination / "device_stats.csv").open("x", newline="", encoding="utf-8") as stats_file, \
             (destination / "device_events.csv").open("x", newline="", encoding="utf-8") as events_file, \
             (destination / "serial.log").open("xb") as wire_log, \
             (destination / "malformed_lines.log").open("x", encoding="utf-8") as bad_log:
            writer = csv.DictWriter(raw_file, fieldnames=CSV_FIELDS)
            writer.writeheader()
            stats_writer = csv.writer(stats_file)
            stats_writer.writerow(["host_utc", "record_json"])
            events_writer = csv.writer(events_file)
            events_writer.writerow(["host_utc", "record_json"])
            port.open()
            if tx:
                tx.start()
                print(f"Recording TX diagnostics from {args.tx_port} at 115200 baud.", flush=True)
            started = time.monotonic()
            manifest["capture_start_utc"] = datetime.now(timezone.utc).isoformat()
            print("Capturing RX at 921600 baud; close other serial monitors. Ctrl+C stops safely.", flush=True)
            report_time = started
            while time.monotonic() - started < args.duration:
                if tx and tx.error:
                    raise serial.SerialException("TX diagnostic capture failed: " + tx.error)
                chunk = port.read_until(b"\n", size=4096)
                host_time = time.monotonic_ns()
                host_utc = datetime.now(timezone.utc).isoformat()
                if chunk: wire_log.write(chunk)
                lines, dropped = framer.feed(chunk)
                if dropped:
                    malformed += dropped
                    bad_log.write(f"{host_utc} {dropped} overlong serial frame(s); see serial.log\n")
                for wire in lines:
                    text = wire.decode("utf-8", errors="replace").strip()
                    try:
                        if text.startswith(("CSI_V1,", "CSI_V2,")):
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
                            audit.record_stats(stats)
                            if stats.get("csi_stalled") is True and audit.stall_reports == 1:
                                print("RX reports CSI stalled while UDP is still arriving. Review this trial.", flush=True)
                            stats_writer.writerow([host_utc, json.dumps(stats)])
                            stats_rows += 1
                        elif text.startswith("BOOT_V1 "):
                            manifest["device_boot_records"].append(parse_device_json(text, "BOOT_V1 "))
                        elif text.startswith("EVENT_V1 "):
                            event = parse_device_json(text, "EVENT_V1 ")
                            if not isinstance(event.get("boot_id"), str) or type(event.get("epoch")) is not int or event["epoch"] <= 0:
                                raise ValueError("invalid acquisition event")
                            events_writer.writerow([host_utc, json.dumps(event)])
                            event_rows += 1
                        else:
                            diagnostics += 1
                    except (ValueError, TypeError) as error:
                        malformed += 1
                        bad_log.write(f"{host_utc} {error}: {text}\n")
                now = time.monotonic()
                if now - report_time >= 5:
                    print(f"{now-started:.0f}s: CSI={audit.count}, stats={stats_rows}, malformed={malformed}, longest_measurement_segment={audit.longest_measurement_s:.1f}s", flush=True)
                    raw_file.flush()
                    stats_file.flush()
                    wire_log.flush()
                    report_time = now
            if framer.pending.startswith((b"CSI_V1,", b"CSI_V2,", b"STATS_V1 ", b"EVENT_V1 ")):
                malformed += 1
                bad_log.write("Capture ended with an incomplete data frame; see serial.log\n")
    except KeyboardInterrupt:
        reason = "user_stopped"
    except (serial.SerialException, OSError) as error:
        reason, error_message = "capture_error", str(error)
    finally:
        port.close()
        elapsed = time.monotonic() - started
        if tx: tx.stop()
        manifest.update(end_utc=datetime.now(timezone.utc).isoformat(), stop_reason=reason)
        metadata_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = audit.summary()
        summary.update(elapsed_seconds=elapsed, malformed_records=malformed,
                       diagnostic_lines=diagnostics, stats_records=stats_rows,
                       device_event_records=event_rows,
                       stop_reason=reason, error=error_message, label_status="unlabeled")
        tx_summary = tx.summary() if tx else None
        summary["tx_diagnostics"] = tx_summary
        quality = assess_quality(summary, args.duration, getattr(args, "min_continuous", 40.), tx_summary)
        summary["quality_gate"] = quality
        summary["quality_gate_required"] = getattr(args, "require_quality", False)
        (destination / "capture_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved {audit.count} CSI rows. Summary: {destination / 'capture_summary.json'}")
    if error_message:
        print(error_message, file=sys.stderr)
    if audit.count == 0:
        print("No CSI. Verify RX firmware/port/921600 baud, TX power, Wi-Fi association and device counters.", file=sys.stderr)
    print("Transport quality: " + ("PASS" if quality["passed"] else "REVIEW: " + "; ".join(quality["reasons"])))
    if error_message or audit.count == 0: return 2
    return 3 if getattr(args, "require_quality", False) and not quality["passed"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, default=921600, choices=[921600])
    parser.add_argument("--duration", type=positive, default=60)
    parser.add_argument("--tx-port", help="Optional transmitter diagnostic port, usually COM4 (115200 baud)")
    parser.add_argument("--require-quality", action="store_true", help="Exit 3 if the provisional transport gate fails")
    parser.add_argument("--min-continuous", type=positive, default=40., help="Required same-profile segment at <=50 ms gaps; capped at 80%% of requested duration")
    parser.add_argument("--condition", choices=["bench", "empty_room", "empty_link", "seated_still", "movement"], required=True)
    parser.add_argument("--subject", default=None)
    parser.add_argument("--distance", type=positive, default=1)
    parser.add_argument("--notes", default="")
    parser.add_argument("--output", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    if args.tx_port and args.tx_port.casefold() == args.port.casefold():
        parser.error("RX and TX diagnostic ports must be different")
    return capture(args)


if __name__ == "__main__":
    raise SystemExit(main())
