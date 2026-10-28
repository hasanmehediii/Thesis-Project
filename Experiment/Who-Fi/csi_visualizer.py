"""Visualize and save ESP32 CSI_DATA emitted by the user's Arduino receiver.

Offline: python csi_visualizer.py --file "Pasted text.txt"
Live:    python csi_visualizer.py --port COM4 --label empty
Ports:   python csi_visualizer.py --list-ports

Dependencies: numpy, matplotlib, pyserial (pyserial only required for live mode).
"""
import argparse
import ast
import csv
import json
from collections import deque
from datetime import datetime
from pathlib import Path
import threading

import numpy as np


def parse_csi_line(line):
    """Parse CSI_DATA,timestamp,mac,rssi,len,first_word_invalid,quoted int array."""
    if not line.startswith('CSI_DATA,'):
        return None
    try:
        row = next(csv.reader([line], skipinitialspace=True))
        if len(row) != 7:
            return None
        tag, timestamp, mac, rssi, declared_len, invalid, raw_text = row
        raw = ast.literal_eval(raw_text)
        if not isinstance(raw, list) or not all(isinstance(v, int) and -128 <= v <= 127 for v in raw):
            return None
        declared_len = int(declared_len)
        if declared_len != len(raw):
            return None  # Do not chart truncated frames.
        first_invalid = int(invalid)
        usable = raw[4:] if first_invalid else raw[:]
        if len(usable) < 2:
            return None
        if len(usable) % 2:
            usable = usable[:-1]
        iq = np.asarray(usable, dtype=np.float64).reshape(-1, 2)
        amplitudes = np.hypot(iq[:, 0], iq[:, 1])
        nonzero = amplitudes[amplitudes > 0]
        return {
            'timestamp_ms': int(timestamp),
            'mac': mac,
            'rssi_dbm': int(rssi),
            'csi_len': declared_len,
            'first_word_invalid': first_invalid,
            'raw_csi': raw,
            'amplitudes': amplitudes,
            'mean_amplitude': float(nonzero.mean()) if len(nonzero) else 0.0,
        }
    except (ValueError, SyntaxError, TypeError, OverflowError, csv.Error, IndexError):
        return None


def make_axes():
    import matplotlib.pyplot as plt
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 9),
                                        gridspec_kw={'height_ratios': [1.1, 1.7, 0.8]})
    fig.subplots_adjust(left=.09, right=.94, top=.93, bottom=.08, hspace=.43)
    return fig, ax1, ax2, ax3


def plot_samples(samples, title, output=None, show=True):
    import matplotlib.pyplot as plt
    if not samples:
        raise ValueError('No complete CSI_DATA records found.')
    t0 = samples[0]['timestamp_ms']
    times = np.array([(s['timestamp_ms'] - t0) / 1000 for s in samples])
    mean = np.array([s['mean_amplitude'] for s in samples])
    rssi = np.array([s['rssi_dbm'] for s in samples])
    width = max(len(s['amplitudes']) for s in samples)
    z = np.full((len(samples), width), np.nan)
    for j, sample in enumerate(samples):
        a = sample['amplitudes']
        z[j, :len(a)] = np.where(a == 0, np.nan, a)
    fig, ax1, ax2, ax3 = make_axes()
    fig.suptitle(title, fontsize=14)
    ax1.plot(times, mean, marker='.', markersize=3)
    ax1.set_ylabel('Mean magnitude (a.u.)')
    ax1.set_xlabel('Time after first sample (seconds)')
    ax1.grid(alpha=.25)
    tmax = max(1, float(times.max()))
    img = ax2.imshow(z.T, origin='lower', aspect='auto', interpolation='nearest',
                     extent=[0, tmax, 0, width], cmap='viridis')
    ax2.set_xlabel('Time after first sample (seconds)')
    ax2.set_ylabel('CSI coefficient pair index')
    ax2.set_title('CSI magnitude heatmap (LLTF / HT-LTF may be combined)')
    fig.colorbar(img, ax=ax2, label='Magnitude (a.u.)', pad=.012)
    ax3.plot(times, rssi, marker='.', markersize=3)
    ax3.set_ylabel('RSSI (dBm)')
    ax3.set_xlabel('Time after first sample (seconds)')
    ax3.grid(alpha=.25)
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=170)
        print(f'Graph saved: {path.resolve()}')
    if show:
        plt.show()
    else:
        plt.close(fig)


COLUMNS = ['timestamp_ms','mac','rssi_dbm','csi_len','first_word_invalid',
           'mean_amplitude','label','amplitudes_json','raw_csi_json']


def save_one(writer, sample, label):
    writer.writerow({
        'timestamp_ms': sample['timestamp_ms'], 'mac': sample['mac'],
        'rssi_dbm': sample['rssi_dbm'], 'csi_len': sample['csi_len'],
        'first_word_invalid': sample['first_word_invalid'],
        'mean_amplitude': round(sample['mean_amplitude'], 4), 'label': label,
        'amplitudes_json': json.dumps(np.round(sample['amplitudes'], 4).tolist()),
        'raw_csi_json': json.dumps(sample['raw_csi'], separators=(',', ':')),
    })


def run_offline(args):
    import matplotlib
    matplotlib.use('Agg')
    samples = []
    with open(args.file, encoding='utf-8-sig', errors='replace') as f:
        for line in f:
            sample = parse_csi_line(line.strip())
            if sample:
                samples.append(sample)
    if not samples:
        raise SystemExit('No complete CSI_DATA records were found in the text file.')
    output = args.image or str(Path(args.file).with_suffix('.png'))
    plot_samples(samples, 'ESP32 CSI — saved receiver log (unlabeled)', output, show=False)
    print(f'Parsed {len(samples)} CSI samples, ' 
          f'from {samples[0]["timestamp_ms"]} to {samples[-1]["timestamp_ms"]} ms.')
    if args.csv:
        path = Path(args.csv)
        with path.open('w', newline='', encoding='utf-8') as out:
            writer = csv.DictWriter(out, fieldnames=COLUMNS)
            writer.writeheader()
            for sample in samples:
                save_one(writer, sample, args.label or 'unlabeled')
        print(f'CSV saved: {path.resolve()}')


def run_live(args):
    try:
        import serial
    except ImportError:
        raise SystemExit('Install pyserial first: python -m pip install pyserial')
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    label = args.label or 'unlabeled'
    output = out_dir / f'csi_{label}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    lock = threading.Lock()
    recent = deque(maxlen=args.history)
    finished = threading.Event()
    stats = {'captured': 0, 'bad_lines': 0}

    try:
        ser = serial.Serial(args.port, args.baud, timeout=.1)
    except serial.SerialException as exc:
        raise SystemExit(
            f'Could not open serial port {args.port}: {exc}\n'
            'If access is denied, another program may already be using the port.\n'
            'Close Arduino Serial Monitor/Serial Plotter, other serial terminals, '
            'and any other running csi_visualizer.py instance, then retry.\n'
            'If it still fails, unplug and reconnect the receiver, run '
            '--list-ports, and use the listed port.'
        ) from None
    print(f'Connected to {args.port}. Receiver sketch should already be running.')
    print(f'Saving every complete CSI_DATA record to {output.resolve()}')
    print('Close the graph window to stop logging safely.')
    f = output.open('w', newline='', encoding='utf-8')
    writer = csv.DictWriter(f, fieldnames=COLUMNS)
    writer.writeheader()

    def reader():
        try:
            while not finished.is_set():
                line = ser.readline().decode('utf-8', errors='replace').strip()
                if not line.startswith('CSI_DATA,'):
                    continue
                sample = parse_csi_line(line)
                if sample is None:
                    stats['bad_lines'] += 1
                    continue
                save_one(writer, sample, label)
                stats['captured'] += 1
                if stats['captured'] % 10 == 0:
                    f.flush()
                with lock:
                    recent.append(sample)
        except serial.SerialException as exc:
            print(f'Serial connection ended: {exc}')
            finished.set()
        finally:
            f.flush()

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    fig, ax1, ax2, ax3 = make_axes()
    fig.suptitle(f'Live ESP32 CSI — label: {label}', fontsize=14)
    line_mean, = ax1.plot([], [], lw=1.5)
    line_rssi, = ax3.plot([], [], lw=1.5)
    img = ax2.imshow(np.zeros((2, 2)), origin='lower', aspect='auto',
                     interpolation='nearest', cmap='viridis')
    fig.colorbar(img, ax=ax2, label='Magnitude (a.u.)', pad=.012)
    ax1.set_ylabel('Mean magnitude (a.u.)')
    ax1.set_xlabel('Time after first sample (seconds)')
    ax1.grid(alpha=.25)
    ax2.set_ylabel('CSI coefficient pair index')
    ax2.set_xlabel('Time after first sample (seconds)')
    ax2.set_title('CSI magnitude heatmap')
    ax3.set_ylabel('RSSI (dBm)')
    ax3.set_xlabel('Time after first sample (seconds)')
    ax3.grid(alpha=.25)
    status = fig.text(.09, .015, 'Waiting for CSI_DATA...', fontsize=10)

    def update(_):
        with lock:
            rows = list(recent)
        if not rows:
            return (line_mean, line_rssi, img, status)
        t0 = rows[0]['timestamp_ms']
        t = np.array([(s['timestamp_ms'] - t0) / 1000 for s in rows])
        mean = np.array([s['mean_amplitude'] for s in rows])
        rssi = np.array([s['rssi_dbm'] for s in rows])
        line_mean.set_data(t, mean)
        line_rssi.set_data(t, rssi)
        for ax in (ax1, ax3):
            ax.relim()
            ax.autoscale_view()
            ax.set_xlim(0, max(1, float(t[-1])))
        width = max(len(s['amplitudes']) for s in rows)
        z = np.full((len(rows), width), np.nan)
        for j, s in enumerate(rows):
            a = s['amplitudes']
            z[j, :len(a)] = np.where(a == 0, np.nan, a)
        img.set_data(z.T)
        img.set_extent([0, max(1, float(t[-1])), 0, width])
        finite = z[np.isfinite(z)]
        if finite.size:
            lo, hi = np.percentile(finite, [5, 95])
            img.set_clim(float(lo), float(max(hi, lo + 1)))
        ax2.set_xlim(0, max(1, float(t[-1])))
        ax2.set_ylim(0, width)
        status.set_text(f'Received: {stats["captured"]} | Ignored malformed lines: '
                        f'{stats["bad_lines"]} | CSV: {output.name}')
        return (line_mean, line_rssi, img, status)

    animation = FuncAnimation(fig, update, interval=500, cache_frame_data=False)
    try:
        plt.show()
    finally:
        finished.set()
        thread.join(timeout=2)
        ser.close()
        f.close()
        print(f'Saved {stats["captured"]} rows to {output.resolve()}')


def main():
    parser = argparse.ArgumentParser(description='ESP32 CSI live grapher + CSV logger')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--port', help='Receiver COM port, e.g. COM4')
    action.add_argument('--file', help='Saved Serial Monitor text output')
    action.add_argument('--list-ports', action='store_true', help='Show available USB serial ports')
    parser.add_argument('--baud', type=int, default=115200)
    parser.add_argument('--label', help='empty, standing, walking, or another experiment label')
    parser.add_argument('--csv', help='Optional CSV output in --file mode')
    parser.add_argument('--image', help='Optional PNG output in --file mode')
    parser.add_argument('--output-dir', default='csi_recordings')
    parser.add_argument('--history', type=int, default=100, help='Recent samples in live graphs')
    args = parser.parse_args()
    if args.list_ports:
        try:
            from serial.tools import list_ports
        except ImportError:
            raise SystemExit('Install pyserial first: python -m pip install pyserial')
        ports = list(list_ports.comports())
        for p in ports:
            print(f'{p.device}: {p.description}')
        if not ports:
            print('No serial ports detected.')
    elif args.file:
        run_offline(args)
    else:
        run_live(args)


if __name__ == '__main__':
    main()
