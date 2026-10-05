import serial
import time

PORT = "COM3"
BAUD = 115200

with serial.Serial(PORT, BAUD, timeout=1) as ser:
    print("Reading COM3 for 10 seconds...")

    start = time.time()

    while time.time() - start < 10:
        raw = ser.readline()

        if raw:
            line = raw.decode("utf-8", errors="ignore").strip()
            print(repr(line))