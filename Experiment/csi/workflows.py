"""File-based dataset preparation, model training and diagnostics."""

import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import GroupShuffleSplit

from . import VERSION
from .core import BINS, FEATURES, Config, read_recording

LABELS = ["empty", "walking"]


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write("\n")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def versions():
    return {"python": platform.python_version(), **{
        name: version(name) for name in
        ("numpy", "scipy", "pandas", "scikit-learn", "joblib", "pyserial")}}


def prepare(raw_root, output, config):
    rows, provenance, quality, signals = [], [], {}, {}
    seen_ids, seen_hashes, domains = set(), set(), set()
    metadata_files = sorted(Path(raw_root).glob("*/metadata.json"))
    if not metadata_files:
        raise ValueError("No recordings found. Use collect or demo first.")
    for file in metadata_files:
        meta = read_json(file)
        recording = meta["recording_id"]
        session = meta["session"]
        label = meta["label"]
        if not isinstance(session, str) or not session.strip() or label not in LABELS:
            raise ValueError(f"Invalid session/label in {file}")
        if meta.get("status") != "complete":
            raise ValueError(f"Incomplete recording {recording}; recollect or exclude its folder")
        if meta.get("channel") != config.channel:
            raise ValueError(f"Recording {recording} uses a different channel")
        if meta.get("firmware_format") != "wroom-lltf128-v1":
            raise ValueError(f"Unknown firmware format in {file}")
        raw_path = file.with_name("raw.txt")
        digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        if recording in seen_ids or digest in seen_hashes:
            raise ValueError("Duplicate recording ID or identical raw file; do not duplicate data")
        seen_ids.add(recording)
        seen_hashes.add(digest)
        domains.add(bool(meta.get("synthetic", False)))
        windows, stats = read_recording(raw_path, config)
        quality[recording] = stats
        if stats.get("wrong_channel") or stats.get("resets_or_reordering"):
            raise ValueError(f"{recording}: channel change or receiver reset; recollect as separate sessions")
        if not windows:
            raise ValueError(f"{recording}: no usable windows. Quality counts: {stats}")
        for index, (features, times, _, _) in enumerate(windows):
            rows.append({"recording_id": recording, "session": session, "label": label,
                         "window_index": index, "start_us": round(times[0] * 1e6), **features})
        signals[recording] = windows
        provenance.append({"metadata": meta, "raw_path": str(raw_path.resolve()), "sha256": digest})
    if len(domains) != 1:
        raise ValueError("Do not mix synthetic and real recordings")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    (output / "signals").mkdir()
    for number, (recording, windows) in enumerate(signals.items()):
        # Numeric filenames avoid treating imported metadata as filesystem paths.
        signal_file = f"signals/recording_{number:04d}.npz"
        quality[recording]["signal_file"] = signal_file
        np.savez_compressed(output / signal_file, bins=BINS,
                            time_seconds=np.stack([w[1] for w in windows]),
                            resampled=np.stack([w[2] for w in windows]),
                            cleaned=np.stack([w[3] for w in windows]))
    pd.DataFrame(rows).to_csv(output / "features.csv", index=False)
    write_json(output / "dataset.json", {"pipeline_version": VERSION, "config": config.to_dict(),
               "features": FEATURES, "bins": BINS.tolist(), "synthetic": domains.pop(),
               "recordings": provenance, "versions": versions()})
    write_json(output / "quality.json", quality)
    return pd.DataFrame(rows), quality


def split_sessions(frame, test_sessions=None, seed=42):
    """No recording/session may straddle train and test."""
    if set(frame.label) != set(LABELS):
        raise ValueError("Training needs both empty and walking recordings")
    if frame.groupby("recording_id").session.nunique().max() != 1:
        raise ValueError("A recording belongs to multiple sessions")
    if frame.groupby("recording_id").label.nunique().max() != 1:
        raise ValueError("A recording has multiple labels")
    for label in LABELS:
        if frame.loc[frame.label == label, "session"].nunique() < 3:
            raise ValueError(f"Collect {label} in at least 3 independent sessions (5+ recommended)")
    if test_sessions:
        if not set(test_sessions) <= set(frame.session):
            raise ValueError("Unknown test session")
        mask = frame.session.isin(test_sessions).to_numpy()
        candidates = [(np.flatnonzero(~mask), np.flatnonzero(mask))]
    else:
        splitter = GroupShuffleSplit(n_splits=100, test_size=0.25, random_state=seed)
        candidates = splitter.split(frame, frame.label, frame.session)
    for train, test in candidates:
        if all(set(frame.iloc[indices].label) == set(LABELS) for indices in (train, test)):
            return train, test
    raise ValueError("Could not hold out sessions with both classes; collect paired classes per session")


def train(dataset, output, test_sessions=None, seed=42):
    dataset, output = Path(dataset), Path(output)
    manifest = read_json(dataset / "dataset.json")
    if manifest["pipeline_version"] != VERSION or manifest["features"] != FEATURES:
        raise ValueError("Dataset pipeline version differs; prepare the raw files again")
    frame = pd.read_csv(dataset / "features.csv", dtype={"session": str, "recording_id": str})
    if not np.isfinite(frame[FEATURES].to_numpy()).all():
        raise ValueError("Dataset contains missing or non-finite features")
    train_indices, test_indices = split_sessions(frame, test_sessions, seed)
    training, testing = frame.iloc[train_indices], frame.iloc[test_indices]
    model = RandomForestClassifier(n_estimators=300, min_samples_leaf=3,
                                   class_weight="balanced", random_state=seed, n_jobs=-1)
    model.fit(training[FEATURES], training.label)
    prediction = model.predict(testing[FEATURES])
    matrix = confusion_matrix(testing.label, prediction, labels=LABELS)
    tn, fp, fn, tp = matrix.ravel()
    metrics = {
        "synthetic": manifest["synthetic"],
        "accuracy": accuracy_score(testing.label, prediction),
        "classification_report": classification_report(testing.label, prediction,
                                                       labels=LABELS, output_dict=True, zero_division=0),
        "confusion_matrix_labels": LABELS, "confusion_matrix": matrix.tolist(),
        "walking_true_positive_rate": float(tp / (tp + fn)),
        "empty_false_positive_rate": float(fp / (fp + tn)),
        "train_sessions": sorted(training.session.unique().tolist()),
        "test_sessions": sorted(testing.session.unique().tolist()),
        "train_recordings": sorted(training.recording_id.unique().tolist()),
        "test_recordings": sorted(testing.recording_id.unique().tolist()),
        "train_windows": len(training), "test_windows": len(testing), "seed": seed,
        "versions": versions(),
    }
    output.mkdir(parents=True, exist_ok=False)
    bundle = {"pipeline_version": VERSION, "model": model, "features": FEATURES,
              "config": manifest["config"], "synthetic": manifest["synthetic"],
              "versions": versions()}
    joblib.dump(bundle, output / "model.joblib")
    write_json(output / "metrics.json", metrics)
    write_json(output / "dataset.json", manifest)
    frame.assign(split=np.where(frame.index.isin(test_indices), "test", "train"))[
        ["recording_id", "session", "label", "window_index", "split"]
    ].to_csv(output / "split.csv", index=False)
    predictions = testing[["recording_id", "session", "label", "window_index", "start_us"]].copy()
    predictions["prediction"] = prediction
    for label, probabilities in zip(model.classes_, model.predict_proba(testing[FEATURES]).T):
        predictions[f"score_{label}"] = probabilities
    predictions.to_csv(output / "test_predictions.csv", index=False)
    pd.DataFrame({"feature": FEATURES, "importance": model.feature_importances_}).sort_values(
        "importance", ascending=False).to_csv(output / "feature_importance.csv", index=False)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay
    fig, axis = plt.subplots(figsize=(6, 5), layout="constrained")
    ConfusionMatrixDisplay(matrix, display_labels=LABELS).plot(ax=axis, colorbar=False)
    axis.set_title("SYNTHETIC smoke test" if manifest["synthetic"] else "Held-out sessions")
    fig.savefig(output / "confusion_matrix.png", dpi=160)
    plt.close(fig)
    return metrics


def load_model(path):
    # joblib/pickle must only be loaded from a trusted local training run.
    bundle = joblib.load(path)
    if bundle.get("pipeline_version") != VERSION or bundle.get("features") != FEATURES:
        raise ValueError("Model pipeline version differs; retrain")
    if bundle["versions"]["scikit-learn"] != version("scikit-learn"):
        raise ValueError("scikit-learn version differs from training; use saved versions or retrain")
    return bundle, Config(**bundle["config"])


def predict_features(bundle, features, threshold=0.65):
    probabilities = bundle["model"].predict_proba(pd.DataFrame([features], columns=FEATURES))[0]
    index = int(np.argmax(probabilities))
    score = float(probabilities[index])
    label = str(bundle["model"].classes_[index]) if score >= threshold else "uncertain"
    return label, score


def plot_recording(recording, output, config):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    windows, quality = read_recording(Path(recording) / "raw.txt", config)
    if not windows:
        raise ValueError(f"No accepted windows: {quality}")
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(11, 7), layout="constrained")
    origin = windows[0][1][0]
    # NaN separators prevent connecting across rejected windows or filter resets.
    times, raw_mean, clean_mean, motion = [], [], [], []
    for _, t, raw, clean in windows:
        times.extend([*(t - origin), np.nan])
        raw_mean.extend([*raw.mean(axis=1), np.nan])
        clean_mean.extend([*clean.mean(axis=1), np.nan])
        motion.extend([*np.sqrt(np.mean((clean - clean.mean(axis=0)) ** 2, axis=1)), np.nan])
    axes[0].plot(times, raw_mean, label="Resampled amplitude", alpha=0.5, linewidth=1)
    axes[0].plot(times, clean_mean, label="Median + low-pass", linewidth=1)
    axes[0].set_ylabel("Mean amplitude (device units)")
    axes[0].legend()
    axes[1].plot(times, motion, linewidth=1)
    axes[1].set_ylabel("Window-centred motion RMS")
    axes[1].set_xlabel("Seconds from first accepted window")
    meta = read_json(Path(recording) / "metadata.json")
    prefix = "SYNTHETIC / " if meta.get("synthetic") else ""
    fig.suptitle(f"{prefix}{meta['recording_id']} / {meta['label']}")
    fig.savefig(output, dpi=160)
    plt.close(fig)
    return quality


def synthetic_recordings(output):
    """Deterministic plumbing check, never evidence of sensing performance."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(2026)
    import csv
    for session in range(4):
        for label in LABELS:
            recording = f"demo_{session}_{label}"
            folder = output / recording
            folder.mkdir()
            write_json(folder / "metadata.json", {
                "recording_id": recording, "session": f"demo_session_{session}",
                "label": label, "channel": 6, "synthetic": True, "status": "complete",
                "firmware_format": "wroom-lltf128-v1", "notes": "Synthetic software test only"})
            phase = rng.uniform(-np.pi, np.pi, 64)
            with (folder / "raw.txt").open("x", newline="", encoding="utf-8") as out:
                writer = csv.writer(out)
                out.write("BOOT: synthetic fixture, not hardware data\n")
                for i in range(601):
                    t = i / 50
                    change = (5.5 if label == "walking" else 0.15) * np.sin(2 * np.pi * 1.5 * t + phase)
                    amplitude = 30 + session + change + rng.normal(0, 0.5, 64)
                    raw = np.empty(128, dtype=int)
                    raw[0::2] = np.rint(amplitude * np.sin(phase)).astype(int)
                    raw[1::2] = np.rint(amplitude * np.cos(phase)).astype(int)
                    writer.writerow(["CSI", i + 1, i * 20000, -45, 6, 128, 1, 0,
                                     json.dumps(raw.tolist(), separators=(",", ":"))])
