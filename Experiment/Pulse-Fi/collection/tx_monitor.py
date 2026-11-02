"""Optional concurrent TX diagnostics with separate raw bytes and host timestamps."""
import csv
import json
import threading
from datetime import datetime, timezone

from protocol import LineAssembler, parse_device_json


class TxMonitor:
    def __init__(self, name, destination):
        self.name, self.destination = name, destination
        self.port = None
        self.thread = None
        self.stop_event = threading.Event()
        self.error = None
        self.stats_records = self.malformed = self.diagnostics = 0
        self.first_stats, self.latest_stats = {}, {}
        self.framer = LineAssembler()

    def start(self):
        import serial
        self.port = serial.Serial(port=None, baudrate=115200, timeout=.25)
        self.port.port, self.port.dtr, self.port.rts = self.name, False, False
        self.port.open()
        self.thread = threading.Thread(target=self._read, name="pulsefi-tx-log", daemon=True)
        self.thread.start()

    def _read(self):
        try:
            with (self.destination/"tx_serial.log").open("xb") as raw, \
                 (self.destination/"tx_stats.csv").open("x", newline="", encoding="utf-8") as target:
                writer = csv.writer(target)
                writer.writerow(["host_utc", "record_json"])
                while not self.stop_event.is_set():
                    chunk = self.port.read_until(b"\n", size=4096)
                    if not chunk: continue
                    raw.write(chunk)
                    lines, dropped = self.framer.feed(chunk)
                    self.malformed += dropped
                    for wire in lines:
                        line = wire.decode("utf-8", errors="replace").strip()
                        if not line.startswith("TX_STATS_V1 "):
                            self.diagnostics += 1
                            continue
                        try:
                            record = parse_device_json(line, "TX_STATS_V1 ")
                            if not isinstance(record.get("boot_id"), str): raise ValueError("TX boot ID missing")
                            self.first_stats.setdefault(record["boot_id"], record.copy())
                            self.latest_stats[record["boot_id"]] = record
                            writer.writerow([datetime.now(timezone.utc).isoformat(), json.dumps(record)])
                            self.stats_records += 1
                            target.flush()
                            raw.flush()
                        except (ValueError, TypeError):
                            self.malformed += 1
                if self.framer.pending.startswith(b"TX_STATS_V1 "):
                    self.malformed += 1
        except Exception as error:
            self.error = str(error)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=2)
            if self.thread.is_alive():
                self.error = self.error or "TX monitor did not stop in time"
                self.port.close()
                self.thread.join(timeout=1)
        if self.port:
            self.port.close()

    def summary(self):
        return {"port": self.name, "baud": 115200, "stats_records": self.stats_records,
                "malformed_records": self.malformed, "diagnostic_lines": self.diagnostics,
                "first_stats": self.first_stats, "latest_stats": self.latest_stats, "error": self.error}
