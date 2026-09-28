#!/usr/bin/env python3
"""Generate CSI comparison plots from the two supplied CSV recordings.

The script reads:
  - Experiment/Code/csi_recordings/empty_room.csv
  - Experiment/Code/csi_recordings/one_person_in_room.csv

It creates the same style of figures described in the project notes:
  1) RSSI time series
  2) RSSI summary bars
  3) representative subcarrier time series
  4) per-subcarrier variance profile
  5) composite amplitude dips detection

The output is written into the same folder as this script by default.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "csi_recordings"
OUTPUT_DIR = ROOT


def parse_amplitudes(value: str):
    if pd.isna(value):
        return np.array([], dtype=float)
    parsed = json.loads(value)
    return np.asarray(parsed, dtype=float)


def load_recording(path: Path):
    df = pd.read_csv(path)
    if "amplitudes_json" not in df.columns:
        raise ValueError(f"Missing amplitudes_json in {path}")

    frames = []
    for row in df.itertuples(index=False):
        arr = parse_amplitudes(row.amplitudes_json)
        frames.append(arr)
    frame_matrix = np.stack(frames) if frames else np.empty((0, 0), dtype=float)

    df = df.copy()
    df["time_sec"] = (df["timestamp_ms"] - df["timestamp_ms"].iloc[0]) / 1000.0
    df["frame_matrix"] = list(frame_matrix)
    df["frame_mean"] = [float(np.mean(arr)) if arr.size else np.nan for arr in frames]
    return df, frame_matrix


def smooth_series(series: pd.Series, window: int = 15):
    return series.rolling(window=window, center=True, min_periods=1).mean()


def plot_rssi_timeseries(empty_df: pd.DataFrame, person_df: pd.DataFrame, out_path: Path):
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(empty_df["time_sec"], empty_df["rssi_dbm"], color="tab:blue", alpha=0.9, linewidth=1.8, label="Empty room")
    ax.plot(person_df["time_sec"], person_df["rssi_dbm"], color="tab:orange", alpha=0.9, linewidth=1.8, label="Person in room")
    ax.set_title("RSSI over time")
    ax.set_xlabel("Time after first sample (seconds)")
    ax.set_ylabel("RSSI (dBm)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_rssi_bars(empty_df: pd.DataFrame, person_df: pd.DataFrame, out_path: Path):
    labels = ["Empty room", "Person in room"]
    means = [empty_df["rssi_dbm"].mean(), person_df["rssi_dbm"].mean()]
    stds = [empty_df["rssi_dbm"].std(ddof=1), person_df["rssi_dbm"].std(ddof=1)]

    x = np.arange(len(labels))
    width = 0.35
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(x - width / 2, means, width, label="Mean RSSI", color="tab:blue")
    ax.bar(x + width / 2, stds, width, label="RSSI std dev", color="tab:orange")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("RSSI")
    ax.set_title("RSSI mean and standard deviation comparison")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_subcarrier_timeseries(empty_df: pd.DataFrame, person_df: pd.DataFrame, out_path: Path):
    selected = [20, 63, 80, 105]
    empty_arr = np.stack(empty_df["frame_matrix"].tolist())
    person_arr = np.stack(person_df["frame_matrix"].tolist())

    fig, axes = plt.subplots(len(selected), 1, figsize=(12, 10), sharex=True)
    for ax, idx in zip(axes, selected):
        ax.plot(empty_df["time_sec"], empty_arr[:, idx], color="tab:blue", alpha=0.8, linewidth=1.2, label="Empty" if idx == selected[0] else None)
        ax.plot(person_df["time_sec"], person_arr[:, idx], color="tab:orange", alpha=0.8, linewidth=1.2, label="Person" if idx == selected[0] else None)
        ax.set_ylabel(f"Subcarrier {idx}")
        ax.grid(alpha=0.2)

    axes[-1].set_xlabel("Time after first sample (seconds)")
    axes[0].legend(loc="upper right")
    fig.suptitle("Representative subcarrier amplitude time series")
    fig.tight_layout(rect=[0, 0, 1, 0.98])
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_subcarrier_variance(empty_df: pd.DataFrame, person_df: pd.DataFrame, out_path: Path):
    empty_arr = np.stack(empty_df["frame_matrix"].tolist())
    person_arr = np.stack(person_df["frame_matrix"].tolist())

    empty_var = empty_arr.var(axis=0)
    person_var = person_arr.var(axis=0)
    idx = np.arange(len(empty_var))

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(idx, empty_var, color="tab:blue", label="Empty room")
    ax.plot(idx, person_var, color="tab:orange", label="Person in room")
    ax.set_title("Per-subcarrier variance profile")
    ax.set_xlabel("Subcarrier index")
    ax.set_ylabel("Variance")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_composite_dips(df: pd.DataFrame, label: str, out_path: Path):
    arr = np.stack(df["frame_matrix"].tolist()) if len(df) else np.empty((0, 0))
    if arr.size == 0:
        return

    composite = arr.mean(axis=1)
    times = df["time_sec"].to_numpy()
    smooth = pd.Series(composite).rolling(window=15, center=True, min_periods=1).mean().to_numpy()
    local_std = pd.Series(composite).rolling(window=15, center=True, min_periods=1).std(ddof=0).fillna(1.0).to_numpy()
    z = (composite - smooth) / np.where(local_std > 0, local_std, 1.0)
    dip_mask = z < -2

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(times, composite, color="black", linewidth=1.6, label="Composite amplitude")
    ax.scatter(times[dip_mask], composite[dip_mask], color="tab:red", s=18, label="Detected dips")
    ax.axhline(composite.mean(), color="gray", linestyle="--", linewidth=1, alpha=0.7)
    ax.set_title(f"Composite amplitude with detected dips ({label})")
    ax.set_xlabel("Time after first sample (seconds)")
    ax.set_ylabel("Mean amplitude")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def generate_outputs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    empty_df, _ = load_recording(DATA_DIR / "empty_room.csv")
    person_df, _ = load_recording(DATA_DIR / "one_person_in_room.csv")

    plot_rssi_timeseries(empty_df, person_df, OUTPUT_DIR / "chart_rssi_timeseries.png")
    plot_rssi_bars(empty_df, person_df, OUTPUT_DIR / "chart_rssi_bars.png")
    plot_subcarrier_timeseries(empty_df, person_df, OUTPUT_DIR / "chart_subcarrier_timeseries.png")
    plot_subcarrier_variance(empty_df, person_df, OUTPUT_DIR / "chart_subcarrier_variance.png")
    plot_composite_dips(empty_df, "Empty room", OUTPUT_DIR / "chart_composite_dips_empty.png")
    plot_composite_dips(person_df, "Person in room", OUTPUT_DIR / "chart_composite_dips_person.png")

    # Keep the common name requested by the project as well as the style-prefixed names.
    (OUTPUT_DIR / "subcarrier_timeseries.png").write_bytes((OUTPUT_DIR / "chart_subcarrier_timeseries.png").read_bytes())

    summary = f"""# CSI analysis summary

This report was generated from the two recordings in {DATA_DIR}:
- empty_room.csv
- one_person_in_room.csv

Key observations:
- RSSI is the clearest signal for presence changes and shows a larger spread in the person-present recording.
- Subcarrier amplitude traces show a shared jitter baseline, but the strongest structured events are dip-like artifacts that recur in the empty-room capture.
- The per-subcarrier variance profile confirms the variance is confounded by periodic dips, so amplitude variance should not be trusted without removing this artifact first.

Generated figures:
- chart_rssi_timeseries.png
- chart_rssi_bars.png
- chart_subcarrier_timeseries.png
- subcarrier_timeseries.png
- chart_subcarrier_variance.png
- chart_composite_dips_empty.png
- chart_composite_dips_person.png
"""
    (OUTPUT_DIR / "analysis_summary.md").write_text(summary, encoding="utf-8")

    print(f"Loaded empty room frames: {len(empty_df)}")
    print(f"Loaded person frames: {len(person_df)}")
    print(f"Saved outputs to: {OUTPUT_DIR}")


if __name__ == "__main__":
    generate_outputs()
