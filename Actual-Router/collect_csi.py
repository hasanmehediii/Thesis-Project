import serial
import argparse
from serial.tools import list_ports
import csv
import ast
import time
from pathlib import Path

PORT = "COM4"
# Must match CONFIG_ESP_CONSOLE_UART_BAUDRATE in the ESP32 sdkconfig.
BAUD_RATE = 921600
DURATION = 60

CSI_COLUMNS = [
    "type", "id", "mac", "rssi", "rate", "sig_mode", "mcs",
    "bandwidth", "smoothing", "not_sounding", "aggregation",
    "stbc", "fec_coding", "sgi", "noise_floor", "ampdu_cnt",
    "channel", "secondary_channel", "local_timestamp", "ant",
    "sig_len", "rx_format", "len", "first_word", "data"
]


def parse_csi(line):
    if not line.startswith("CSI_DATA,"):
        return None

    try:
        row = next(csv.reader([line]))

        if len(row) != len(CSI_COLUMNS):
            return None

        data = dict(zip(CSI_COLUMNS, row))

        return {
            "id": int(data["id"]),
            "mac": data["mac"],
            "rssi": int(data["rssi"]),
            "channel": int(data["channel"]),
            "local_timestamp": int(data["local_timestamp"]),
            "csi_len": int(data["len"]),
            "first_word": int(data["first_word"]),
            "csi_data": ast.literal_eval(data["data"])
        }

    except Exception:
        return None


def collect(label, trial, port=PORT):
    folder = Path("dataset") / label
    folder.mkdir(parents=True, exist_ok=True)

    filename = folder / f"{label}_trial_{trial:02d}.csv"

    print()
    print(f"Label    : {label}")
    print(f"Trial    : {trial}")
    print(f"Duration : {DURATION} seconds")
    print(f"Output   : {filename}")
    print()

    input("Press ENTER to start recording...")

    rows = []
    serial_lines = 0
    csi_lines = 0
    parse_failures = 0
    first_received_line = None

    with serial.Serial(port, BAUD_RATE, timeout=1) as ser:

        time.sleep(1)

        start_time = time.time()

        while time.time() - start_time < DURATION:

            raw = ser.readline()

            if not raw:
                continue

            line = raw.decode("utf-8", errors="ignore").strip()

            if not line:
                continue

            serial_lines += 1
            if first_received_line is None:
                first_received_line = line[:200]

            if line.startswith("CSI_DATA,"):
                csi_lines += 1

            record = parse_csi(line)

            if record is None:
                if line.startswith("CSI_DATA,"):
                    parse_failures += 1
                continue

            elapsed = time.time() - start_time

            rows.append({
                "label": label,
                "trial": trial,
                "elapsed_time": elapsed,
                "packet_id": record["id"],
                "mac": record["mac"],
                "rssi": record["rssi"],
                "channel": record["channel"],
                "local_timestamp": record["local_timestamp"],
                "csi_len": record["csi_len"],
                "first_word": record["first_word"],
                "csi_data": str(record["csi_data"])
            })

            print(
                f"\rTime: {elapsed:5.1f}s | "
                f"Packets: {len(rows)}",
                end=""
            )

    with open(filename, "w", newline="") as f:

        writer = csv.DictWriter(
            f,
            fieldnames=[
                "label",
                "trial",
                "elapsed_time",
                "packet_id",
                "mac",
                "rssi",
                "channel",
                "local_timestamp",
                "csi_len",
                "first_word",
                "csi_data"
            ]
        )

        writer.writeheader()
        writer.writerows(rows)

    print()
    print()
    print("Recording complete.")
    print(f"Packets saved: {len(rows)}")
    print(f"File: {filename}")

    if not rows:
        print()
        print("No CSI packets were saved.")
        print(f"Serial lines received: {serial_lines}")
        print(f"CSI_DATA lines seen : {csi_lines}")
        print(f"CSI parse failures  : {parse_failures}")
        print(f"Port / baud         : {port} / {BAUD_RATE}")
        if first_received_line:
            print(f"First serial line   : {first_received_line!r}")
        else:
            print("The ESP32 sent no serial data. Check the COM port, cable, and firmware.")


def show_ports():
    ports = sorted(list_ports.comports())
    if not ports:
        print("No serial ports found. Reconnect the ESP32 with a USB data cable.")
    for port in ports:
        print(f"  {port.device}: {port.description}")
    return ports


def main():
    parser = argparse.ArgumentParser(description="Record ESP32 CSI packets.")
    parser.add_argument("--port", default=PORT, help=f"ESP32 serial port (default: {PORT})")
    parser.add_argument("--list-ports", action="store_true", help="List available serial ports and exit")
    args = parser.parse_args()

    if args.list_ports:
        show_ports()
        return 0

    ports = list_ports.comports()
    if args.port.upper() not in {port.device.upper() for port in ports}:
        print(f"Serial port {args.port} is not available. Available ports:")
        show_ports()
        print("Use: py collect_csi.py --port COM<number>")
        return 1

    label = input("Enter label (empty/person1/person2/etc): ").strip()
    trial = 1
    while True:
        try:
            collect(label, trial, args.port)
        except serial.SerialException as exc:
            print(f"\nSerial connection failed: {exc}")
            print("Reconnect the ESP32 and check its COM number. Close any serial monitor.")
            show_ports()
            return 1

        print()
        choice = input(
            "Press ENTER for another trial, or type q to quit: "
        ).strip().lower()
        if choice == "q":
            print("Data collection stopped.")
            return 0
        trial += 1


if __name__ == "__main__":
    raise SystemExit(main())
