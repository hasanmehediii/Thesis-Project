"""Run from Experiment: python -m csi --help."""

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import serial

from .core import Config, WindowStream, parse_line, process_window
from .workflows import (LABELS, load_model, plot_recording, predict_features, prepare,
                        synthetic_recordings, train, versions, write_json)


def positive(value):
    number = float(value)
    if not 0 < number < float("inf"):
        raise argparse.ArgumentTypeError("must be positive and finite")
    return number


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value):
        raise argparse.ArgumentTypeError("use 1-80 letters, digits, underscores or hyphens")
    return value


def serial_lines(port):
    """Keep partial reads across timeouts; never parse a truncated serial row."""
    pending = b""
    while True:
        part = port.read_until(b"\n", size=4096)
        pending += part
        if len(pending) > 8192:
            raise ValueError("Serial line exceeds 8192 bytes; check firmware and baud rate")
        if pending.endswith(b"\n"):
            yield pending.decode("utf-8", errors="replace")
            pending = b""
        else:
            yield None


def open_serial(args):
    connection = serial.Serial(port=None, baudrate=args.baud, timeout=0.5)
    connection.dtr = False
    connection.rts = False
    connection.port = args.port
    connection.open()
    return connection


def collect(args):
    folder = Path(args.output) / args.recording
    folder.mkdir(parents=True, exist_ok=False)
    meta = {"recording_id": args.recording, "session": args.session,
            "label": args.label, "room": args.room, "person": args.person,
            "distance_m": args.distance, "notes": args.notes, "channel": args.channel,
            "board": "ESP32-WROOM-32", "idf_version": args.idf_version,
            "firmware_format": "wroom-lltf128-v1", "synthetic": False,
            "port": args.port, "baud": args.baud, "requested_seconds": args.seconds,
            "started_utc": datetime.now(timezone.utc).isoformat(), "status": "failed",
            "versions": versions()}
    counts = {"valid_packets": 0, "malformed_csi": 0, "log_lines": 0}
    first = last = None
    previous_packet = None
    elapsed = 0
    try:
        with open_serial(args) as port, (folder / "raw.txt").open("x", encoding="utf-8") as output:
            print(f"Prepare {args.label}; recording starts in {args.delay:g} seconds.", flush=True)
            # Drain input during the delay, so old packets do not enter the recording.
            until = time.monotonic() + args.delay
            while time.monotonic() < until:
                port.read_until(b"\n", size=4096)
            port.reset_input_buffer()
            # Discard any row cut in half by clearing the buffer.
            port.read_until(b"\n", size=4096)
            print("Recording now. Keep the activity unchanged.", flush=True)
            start = last_report = time.monotonic()
            for line in serial_lines(port):
                now = time.monotonic()
                elapsed = now - start
                if elapsed >= args.seconds:
                    break
                if line is not None:
                    output.write(line)  # Preserve logs and malformed rows too.
                    try:
                        packet = parse_line(line)
                    except ValueError:
                        counts["malformed_csi"] += 1
                        packet = None
                    else:
                        if packet is None:
                            counts["log_lines"] += 1
                    if packet is not None:
                        if packet.channel != args.channel:
                            raise ValueError("Receiver channel differs from --channel")
                        if previous_packet and (packet.time_us <= previous_packet.time_us
                                                or packet.rx_id <= previous_packet.rx_id):
                            raise ValueError("Receiver restarted/reordered packets; start a new recording")
                        previous_packet = packet
                        counts["valid_packets"] += 1
                        first = packet.time_us if first is None else first
                        last = packet.time_us
                if now - last_report >= 5:
                    print(f"{elapsed:.0f}s: {counts['valid_packets']} valid CSI packets", flush=True)
                    output.flush()
                    last_report = now
                if counts["valid_packets"] == 0 and elapsed > 10:
                    raise ValueError("No valid CSI in 10 seconds; check TX, port, baud and firmware")
            if counts["valid_packets"] < 2:
                raise ValueError("Recording contains fewer than two valid packets")
            meta["status"] = "complete"
    except KeyboardInterrupt:
        meta["status"] = "interrupted"
        print("Stopped; partial raw file preserved. Recollect before preparing the dataset.")
    finally:
        meta.update(counts)
        meta["elapsed_seconds"] = elapsed
        meta["receiver_span_seconds"] = (last - first) / 1e6 if first is not None and last is not None else 0
        span = meta["receiver_span_seconds"]
        meta["observed_packets_per_second"] = (counts["valid_packets"] - 1) / span if span > 0 else 0
        write_json(folder / "metadata.json", meta)
    print(f"Saved {folder}; status={meta['status']}, rate={meta['observed_packets_per_second']:.1f} Hz")


def predict(args):
    bundle, config = load_model(args.model)
    if bundle["synthetic"] and args.port:
        raise ValueError("Synthetic model is only for replay smoke tests; train on real data for live use")
    stream = WindowStream(config)
    last_valid = time.monotonic()
    malformed = 0

    def consume(line):
        nonlocal last_valid, malformed
        if line is None:
            return
        try:
            packet = parse_line(line)
        except ValueError:
            malformed += 1
            if malformed == 1 or malformed % 50 == 0:
                print(f"UNKNOWN: malformed CSI rows={malformed}", flush=True)
            return
        if packet is None:
            return
        last_valid = time.monotonic()
        before = sum(stream.stats.values())
        completed = stream.push(packet)
        if sum(stream.stats.values()) > before:
            print("UNKNOWN: channel/time discontinuity or missing windows", flush=True)
        if completed is None:
            return
        try:
            features, _, _, _ = process_window(*completed, config)
        except ValueError as exc:
            print(f"UNKNOWN: poor signal window ({exc})", flush=True)
            return
        label, score = predict_features(bundle, features, args.threshold)
        prefix = "SYNTHETIC " if bundle["synthetic"] else ""
        print(f"{prefix}{completed[0]:.2f}s {label.upper()} score={score:.3f}", flush=True)

    if args.replay:
        with open(args.replay, encoding="utf-8", errors="replace") as source:
            for line in source:
                consume(line)
    else:
        with open_serial(args) as port:
            port.reset_input_buffer()
            print("Listening; predictions use completed windows. Ctrl+C to stop.", flush=True)
            for line in serial_lines(port):
                # Check before consume so delayed packets cannot bridge a stale period.
                if time.monotonic() - last_valid > 3:
                    print("UNKNOWN: no valid CSI for 3 seconds", flush=True)
                    stream.clear()
                    last_valid = time.monotonic()
                consume(line)


def config_for(args):
    return Config(sample_rate=args.sample_rate, window_seconds=args.window,
                  cutoff_hz=args.cutoff, median_size=args.median, channel=args.channel)


def add_processing(parser):
    parser.add_argument("--sample-rate", type=positive, default=50)
    parser.add_argument("--window", type=positive, default=2)
    parser.add_argument("--cutoff", type=positive, default=8)
    parser.add_argument("--median", type=int, choices=[1, 3, 5], default=3)
    parser.add_argument("--channel", type=int, choices=range(1, 15), default=6)


def main():
    parser = argparse.ArgumentParser(description="ESP32 CSI: record -> clean -> train -> predict")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ports", help="List USB serial ports")
    record = commands.add_parser("collect", help="Save a labelled recording without overwriting")
    record.add_argument("--port", required=True)
    record.add_argument("--baud", type=int, default=460800)
    record.add_argument("--recording", required=True, type=identifier)
    record.add_argument("--session", required=True, type=identifier)
    record.add_argument("--label", required=True, choices=LABELS)
    record.add_argument("--room", required=True)
    record.add_argument("--person", default="none")
    record.add_argument("--distance", required=True, type=positive)
    record.add_argument("--notes", default="")
    record.add_argument("--idf-version", default="5.4.2")
    record.add_argument("--channel", type=int, choices=range(1, 15), default=6)
    record.add_argument("--seconds", type=positive, default=60)
    record.add_argument("--delay", type=positive, default=15)
    record.add_argument("--output", default="data/raw")
    prep = commands.add_parser("prepare", help="Validate, denoise and extract window features")
    prep.add_argument("--raw", default="data/raw")
    prep.add_argument("--output", default="data/processed/run01")
    add_processing(prep)
    fit = commands.add_parser("train", help="Train Random Forest with held-out sessions")
    fit.add_argument("--dataset", default="data/processed/run01")
    fit.add_argument("--output", default="models/run01")
    fit.add_argument("--test-session", action="append", help="Repeat to reserve specific sessions")
    fit.add_argument("--seed", type=int, default=42)
    plot = commands.add_parser("plot", help="Export before/after filtering plot")
    plot.add_argument("--recording", required=True)
    plot.add_argument("--output", required=True)
    add_processing(plot)
    live = commands.add_parser("predict", help="Live serial or offline raw replay")
    source = live.add_mutually_exclusive_group(required=True)
    source.add_argument("--port")
    source.add_argument("--replay")
    live.add_argument("--baud", type=int, default=460800)
    live.add_argument("--model", default="models/run01/model.joblib")
    live.add_argument("--threshold", type=float, default=0.65)
    demo = commands.add_parser("demo", help="Synthetic end-to-end SOFTWARE check, no accuracy claim")
    demo.add_argument("--output", default="demo-output")
    args = parser.parse_args()
    try:
        if args.command == "ports":
            from serial.tools import list_ports
            ports = list(list_ports.comports())
            for port in ports:
                print(f"{port.device}: {port.description}")
            if not ports:
                print("No serial ports found; connect the receiver with a data USB cable.")
        elif args.command == "collect":
            collect(args)
        elif args.command == "prepare":
            frame, quality = prepare(args.raw, args.output, config_for(args))
            print(f"Saved {len(frame)} windows to {args.output}")
            print(json.dumps(quality, indent=2))
        elif args.command == "train":
            metrics = train(args.dataset, args.output, args.test_session, args.seed)
            print(json.dumps(metrics, indent=2))
        elif args.command == "plot":
            print(json.dumps(plot_recording(args.recording, args.output, config_for(args)), indent=2))
        elif args.command == "predict":
            if not 0.5 <= args.threshold <= 1:
                raise ValueError("threshold must be between 0.5 and 1")
            predict(args)
        elif args.command == "demo":
            output = Path(args.output)
            output.mkdir(parents=True, exist_ok=False)
            synthetic_recordings(output / "raw")
            prepare(output / "raw", output / "processed", Config())
            train(output / "processed", output / "model")
            plot_recording(output / "raw/demo_0_walking", output / "signal.png", Config())
            print(f"Synthetic pipeline check finished: {output}. This is NOT detection accuracy.")
    except KeyboardInterrupt:
        print("Stopped.")
    except (ValueError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
