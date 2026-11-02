"""Manifest-driven, label-blind exploration of the ten 82.5 cm CSI trials.

Raw byte positions are called slots, not independently verified subcarriers.
Manual BPM is used only after spectral candidates have been calculated.
"""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from preprocessing import dsp


DEFAULT_CONFIG = {
    "version": "ten_trials_offline_v1", "fs_hz": 80.0,
    "max_gap_s": 0.05, "min_segment_s": 20.0, "edge_s": 5.0,
    "band_hz": [0.8, 2.17], "prototype_order": 3, "pad_samples": 21,
    "savgol_samples": 15, "savgol_order": 3, "welch_s": 10.0,
    "window_lengths_s": [10, 20, 30], "window_stride_s": 5,
    "fixed_example_slot": 20, "aggregation": "median_unit_band_power_per_slot",
    "profile": "dominant_128byte_LLTF_OFDM_or_HT20_unaggregated_data_per_trial",
    "labels_used_for_processing_or_peak_selection": False,
    "training_or_accuracy_validation": False,
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def write_csv(path, records):
    if not records:
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def local_path(root, relative):
    result = (root / relative.replace("\\", "/")).resolve()
    if not result.is_relative_to(root.resolve()):
        raise ValueError("Dataset path escaped the project root.")
    return result


def select_measurement_profile(rows):
    """One acquisition epoch/channel and one dominant OFDM/HT20 LLTF profile."""
    epochs = {r.get("acquisition_epoch") or None for r in rows}
    if len(epochs) != 1:
        raise ValueError("Split acquisition epochs before preprocessing; never join recovered CSI.")
    eligible = [r.get("sig_mode") in ("0", "1") and all(r.get(k) == v for k,v in {
        "csi_len_bytes": "128", "bandwidth_mhz": "20", "secondary_channel": "0",
        "stbc": "0", "frame_type": "2"}.items()) and r.get("aggregation") in (None, "", "0") for r in rows]
    channels = {r["channel"] for r, keep in zip(rows, eligible) if keep}
    if len(channels) != 1:
        raise ValueError("Expected a single measurement channel.")
    counts = Counter(r["sig_mode"] for r, keep in zip(rows, eligible) if keep)
    if not counts:
        raise ValueError("No matching legacy OFDM/HT20 measurement records.")
    selected_mode = max(counts, key=lambda mode:(counts[mode], -int(mode)))
    return np.array([keep and r["sig_mode"] == selected_mode for r,keep in zip(rows,eligible)]), selected_mode


def load_dataset(root):
    root = Path(root).resolve()
    manifest_path = root / "data/dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {(c, n) for c in ("empty_link", "seated_still") for n in range(1, 6)}
    if len(manifest["trials"]) != 10 or {(r["condition"], r["trial_number"]) for r in manifest["trials"]} != expected:
        raise ValueError("Expected exactly five trials in each condition.")
    dataset = []
    hashes = {str(manifest_path.relative_to(root)): sha256(manifest_path)}
    for entry in manifest["trials"]:
        folder = local_path(root, entry["raw_session_directory"])
        copy = local_path(root, entry["csv_copy"])
        for path in [folder / name for name in ("raw.csv", "session.json", "capture_summary.json", "manual_reference.json", "device_stats.csv")] + [copy]:
            hashes[str(path.relative_to(root))] = sha256(path)
        if sha256(folder / "raw.csv") != entry["csv_sha256"] or sha256(copy) != entry["csv_sha256"]:
            raise ValueError(f"CSV integrity mismatch: {folder}")
        with (folder / "raw.csv").open(newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        if len(rows) != entry["valid_csi_rows"] or not rows:
            raise ValueError("Row count differs from the dataset manifest.")
        if {r["session_id"] for r in rows} != {entry["session_id"]} or len({r["boot_id"] for r in rows}) != 1 or len({r["source_mac"] for r in rows}) != 1:
            raise ValueError("Split changed sessions, boots or sources before analysis.")
        if any(int(r["csi_len_bytes"]) != 128 for r in rows):
            raise ValueError("Review a different LTF byte layout separately.")
        payload = np.array([json.loads(r["csi_i8_json"]) for r in rows], dtype=np.float64)
        if payload.shape != (len(rows), 128) or not np.isfinite(payload).all() or np.any((payload < -128) | (payload > 127)) or np.any(payload != np.floor(payload)):
            raise ValueError("Invalid signed CSI byte payload.")
        timestamp = np.array([int(r["device_time_us"]) for r in rows], dtype=np.int64)
        times = (timestamp - timestamp[0]) / 1e6
        if np.any(np.diff(timestamp) <= 0):
            raise ValueError("Do not sort away duplicate or reversed device timestamps.")
        amp = np.hypot(payload[:, 0::2], payload[:, 1::2])
        valid = np.ones_like(amp, dtype=bool)
        first_invalid = np.array([int(r["first_word_invalid"]) != 0 for r in rows])
        valid[first_invalid, :2] = False
        selected, selected_mode = select_measurement_profile(rows)
        if selected.sum() < 2:
            raise ValueError("Too few matching LLTF measurement records.")
        selected_amp = amp[selected]
        keep = valid[selected].all(axis=0) & (np.std(selected_amp, axis=0) > 1e-12)
        reference = json.loads((folder / "manual_reference.json").read_text(encoding="utf-8"))
        if reference["heart_rate_bpm"] != entry["heart_rate_bpm"] or reference["condition"] != entry["condition"] or reference["trial_number"] != entry["trial_number"]:
            raise ValueError("Reference metadata differs from the dataset manifest.")
        if entry["condition"] == "empty_link" and entry["heart_rate_bpm"] is not None:
            raise ValueError("No-person controls must not carry a BPM label.")
        trial = {
            **entry, "name": ("E" if entry["condition"] == "empty_link" else "S") + str(entry["trial_number"]),
            "folder": folder, "rows": rows, "t_all": times, "amplitude_all": amp,
            "selected_sig_mode": int(selected_mode),
            "valid_all": valid, "selected": selected, "selected_row_indices": np.flatnonzero(selected),
            "endpoint_hits": ((payload[:, 0::2] == -128) | (payload[:, 0::2] == 127) |
                              (payload[:, 1::2] == -128) | (payload[:, 1::2] == 127)),
            "t": times[selected], "amplitude": selected_amp, "keep": keep,
            "rssi_all": np.array([int(r["rssi_dbm"]) for r in rows]),
            "rssi": np.array([int(r["rssi_dbm"]) for r in rows])[selected],
            "boot_id": rows[0]["boot_id"], "start_utc": rows[0]["host_utc"],
            "source_mac": rows[0]["source_mac"],
            "summary": json.loads((folder / "capture_summary.json").read_text(encoding="utf-8")),
            "mcs_counts": dict(Counter(r["mcs"] for r in rows)),
        }
        dataset.append(trial)
    common = np.logical_and.reduce([trial["keep"] for trial in dataset])
    if not common.any():
        raise ValueError("No common provisional feature slots.")
    for trial in dataset:
        trial["slots"] = np.flatnonzero(common)
        trial["values"] = trial["amplitude"][:, common]
    return {"root": root, "manifest": manifest, "trials": dataset, "hashes": hashes,
            "slots": np.flatnonzero(common)}


def verify_inputs(dataset):
    for relative, expected in dataset["hashes"].items():
        if sha256(dataset["root"] / relative) != expected:
            raise ValueError(f"Input changed during analysis: {relative}")
    return len(dataset["hashes"])


def raw_metrics(dataset):
    result = []
    for trial in dataset["trials"]:
        values, times = trial["values"], trial["t"]
        intervals = np.diff(times)
        rssi = trial["rssi"]
        mean, std = values.mean(axis=0), values.std(axis=0)
        common_amplitude = np.median(values / mean, axis=1)
        result.append({
            "trial": trial["name"], "condition": trial["condition"], "trial_number": trial["trial_number"],
            "session_id": trial["session_id"], "boot_id": trial["boot_id"], "start_utc": trial["start_utc"],
            "reference_bpm": trial["heart_rate_bpm"], "raw_rows": len(trial["rows"]),
            "ht20_rows": len(times) if trial["selected_sig_mode"] == 1 else 0,
            "selected_profile_rows": len(times), "selected_sig_mode": trial["selected_sig_mode"],
            "excluded_other_phy_rows": int((~trial["selected"]).sum()),
            "ht20_span_s": float(times[-1] - times[0]), "ht20_rate_hz": float((len(times)-1)/(times[-1]-times[0])),
            "median_interval_ms": float(np.median(intervals)*1000),
            "p95_interval_ms": float(np.quantile(intervals, .95)*1000),
            "max_gap_ms": float(intervals.max()*1000), "gaps_over_50ms": int((intervals > .05).sum()),
            "rssi_mean_dbm": float(rssi.mean()), "rssi_sd_db": float(rssi.std()),
            "median_slot_mean_amplitude": float(np.median(mean)), "median_slot_sd": float(np.median(std)),
            "median_slot_cv": float(np.median(std/mean)),
            "common_amplitude_rssi_corr": float(np.corrcoef(common_amplitude, rssi)[0, 1]),
            "common_feature_slots": len(trial["slots"]),
            "endpoint_hit_fraction": float(np.mean(trial["endpoint_hits"][trial["selected"]][:, trial["slots"]])),
        })
    return result


def segment_inventory(trial, gap_s, min_segment_s=20.0, edge_s=5.0):
    output = []
    for index, section in enumerate(dsp.contiguous_slices(trial["t"], gap_s)):
        duration = float(trial["t"][section.stop-1] - trial["t"][section.start])
        output.append({"segment_id": index, "section": section, "duration_s": duration,
                       "processable": duration >= min_segment_s,
                       "core_s": max(0.0, duration - 2*edge_s) if duration >= min_segment_s else 0.0})
    return output


def aggregate_spectrum(frequencies, density, band):
    """Equal weight for each slot; no BPM reference is accepted by this function."""
    selected = (frequencies >= band[0]) & (frequencies <= band[1])
    df = float(frequencies[1] - frequencies[0])
    normalization = density[selected].sum(axis=0) * df
    if np.any(normalization <= np.finfo(float).tiny):
        raise ValueError("Undefined spectral normalization for a zero-power slot.")
    normalized = density / normalization
    aggregate = np.median(normalized, axis=1)
    peak_index = np.flatnonzero(selected)[np.argmax(aggregate[selected])]
    return aggregate, {
        "spectral_candidate_bpm": float(frequencies[peak_index] * 60),
        "peak_to_band_median": float(aggregate[peak_index] / np.median(aggregate[selected])),
        "per_slot_peak_bpm": frequencies[np.flatnonzero(selected)[np.argmax(density[selected], axis=0)]] * 60,
    }


def process_trial(trial, config):
    fs = config["fs_hz"]
    sos = dsp.butterworth_bandpass_sos(*config["band_hz"], fs, config["prototype_order"])
    inventory = segment_inventory(trial, config["max_gap_s"], config["min_segment_s"], config["edge_s"])
    segments = []
    densities, raw_densities, weights = [], [], []
    nperseg = int(round(fs * config["welch_s"]))
    for item in inventory:
        if not item["processable"]:
            continue
        section = item["section"]
        resampled = dsp.resample_contiguous(trial["t"][section], trial["values"][section], fs, config["max_gap_s"])
        raw = resampled["values"]
        dc = raw - raw.mean(axis=0)
        filtered = dsp.zero_phase_sos(sos, dc, config["pad_samples"])
        smoothed = dsp.savgol_smooth(filtered, config["savgol_samples"], config["savgol_order"])
        t = resampled["time_s"]
        edge = (t >= t[0]+config["edge_s"]) & (t <= t[-1]-config["edge_s"])
        segment = {"segment_id": item["segment_id"], "t": t, "raw": raw, "dc": dc,
                   "filtered": filtered, "smoothed": smoothed, "edge_valid": edge,
                   "source_left_row": trial["selected_row_indices"][section][resampled["left_source_index"]],
                   "source_right_row": trial["selected_row_indices"][section][resampled["right_source_index"]],
                   "source_bracket_gap_s": resampled["source_bracket_gap_s"],
                   "nearest_source_distance_s": resampled["nearest_source_distance_s"]}
        segments.append(segment)
        if edge.sum() >= nperseg:
            post = dsp.welch_psd(smoothed[edge], fs, nperseg)
            before = dsp.welch_psd(dc[edge], fs, nperseg)
            densities.append(post["density"])
            raw_densities.append(before["density"])
            weights.append(post["segment_count"])
    record = {"trial": trial["name"], "condition": trial["condition"], "trial_number": trial["trial_number"],
              "session_id": trial["session_id"], "reference_bpm": trial["heart_rate_bpm"],
              "gap_limit_ms": config["max_gap_s"]*1000,
              "total_segments": len(inventory), "processed_segments": len(segments),
              "longest_segment_s": max(i["duration_s"] for i in inventory),
              "edge_valid_samples": int(sum(s["edge_valid"].sum() for s in segments)),
              "edge_valid_s": float(sum(s["edge_valid"].sum() for s in segments)/fs),
              "welch_10s_windows": int(sum(weights)), "spectral_candidate_bpm": None,
              "acf_candidate_bpm": None, "acf_peak": None, "peak_to_band_median": None,
              "raw_hr_band_fraction": None, "fractional_filtered_rms": None,
              "raw_spectral_candidate_bpm": None,
              "manual_reference_difference_bpm": None}
    spectral = None
    if weights:
        frequencies = post["frequency_hz"]
        density = np.average(np.stack(densities), axis=0, weights=weights)
        raw_density = np.average(np.stack(raw_densities), axis=0, weights=weights)
        aggregate, candidate = aggregate_spectrum(frequencies, density, config["band_hz"])
        raw_aggregate, raw_candidate = aggregate_spectrum(frequencies, raw_density, config["band_hz"])
        df = frequencies[1]-frequencies[0]
        band = (frequencies >= config["band_hz"][0]) & (frequencies <= config["band_hz"][1])
        broad = (frequencies >= .1) & (frequencies <= 10)
        band_fraction = np.median(raw_density[band].sum(axis=0) / raw_density[broad].sum(axis=0))
        longest = max(segments, key=lambda s:int(s["edge_valid"].sum()))
        lag, acf = dsp.normalized_autocorrelation(longest["smoothed"][longest["edge_valid"]], fs, 2.)
        median_acf = np.median(acf, axis=1)
        acf_candidate = dsp.acf_peak(lag, median_acf, *config["band_hz"])
        record.update({k: candidate[k] for k in ("spectral_candidate_bpm", "peak_to_band_median")})
        record.update(raw_hr_band_fraction=float(band_fraction),
                      raw_spectral_candidate_bpm=raw_candidate["spectral_candidate_bpm"],
                      fractional_filtered_rms=float(np.sqrt(np.median((density[band].sum(axis=0)*df) / trial["values"].mean(axis=0)**2))))
        if acf_candidate:
            record.update(acf_candidate_bpm=acf_candidate["equivalent_bpm"], acf_peak=acf_candidate["acf"])
        # Comparisons are calculated only after label-blind signal processing.
        if trial["heart_rate_bpm"] is not None:
            record["manual_reference_difference_bpm"] = abs(record["spectral_candidate_bpm"]-trial["heart_rate_bpm"])
        spectral = {"frequency_hz": frequencies, "density": density, "raw_density": raw_density,
                    "aggregate": aggregate, "raw_aggregate": raw_aggregate,
                    "per_slot_peak_bpm": candidate["per_slot_peak_bpm"],
                    "acf_lag_s": lag, "median_acf": median_acf}
    return {"trial": trial, "config": config, "inventory": inventory, "segments": segments,
            "record": record, "spectral": spectral}


def make_windows(processed, seconds, fs=80., stride_s=5.):
    length, stride = int(round(seconds*fs)), int(round(stride_s*fs))
    arrays, info = [], []
    for result in processed:
        trial = result["trial"]
        for segment in result["segments"]:
            valid = np.flatnonzero(segment["edge_valid"])
            if len(valid) < length:
                continue
            for start in range(int(valid[0]), int(valid[-1])-length+2, stride):
                values = segment["smoothed"][start:start+length]
                std = values.std(axis=0)
                if np.any(std < 1e-12):
                    continue
                normalized = (values-values.mean(axis=0))/std
                arrays.append(normalized.astype(np.float32))
                info.append({"trial": trial["name"], "condition": trial["condition"],
                    "window_id": f"{trial['session_id']}_seg{segment['segment_id']:03d}_sample{start}",
                    "session_id": trial["session_id"], "segment_id": segment["segment_id"],
                    "start_s": float(segment["t"][start]), "end_s": float(segment["t"][start]+seconds),
                    "manual_trial_reference_bpm": trial["heart_rate_bpm"],
                    "label_synchronized": False, "normalization": "per_window_per_slot_zscore"})
    features = len(processed[0]["trial"]["slots"])
    return (np.stack(arrays) if arrays else np.empty((0, length, features), dtype=np.float32)), info


def run_processing(dataset, config=None):
    config = dict(DEFAULT_CONFIG if config is None else config)
    source_hashes = {p: sha256(dataset["root"]/p) for p in ("preprocessing/dsp.py", "notebooks/trial_analysis.py")}
    digest = hashlib.sha256(json.dumps({"config": config, "sources": source_hashes,
        "inputs": dataset["hashes"]}, sort_keys=True).encode()).hexdigest()
    out = dataset["root"] / "data/processed" / (config["version"]+"_"+digest[:10])
    out.mkdir(parents=True, exist_ok=True)
    processed = [process_trial(trial, config) for trial in dataset["trials"]]
    for result in processed:
        arrays = {"slot_ids": dataset["slots"]}
        for segment in result["segments"]:
            for key, value in segment.items():
                if key != "segment_id":
                    arrays[f"seg{segment['segment_id']:03d}_{key}"] = value
        if result["spectral"]:
            arrays.update({"spectrum_"+key: value for key,value in result["spectral"].items()})
        np.savez_compressed(out / (result["trial"]["name"]+"_stages.npz"), **arrays)
    window_counts = []
    for seconds in config["window_lengths_s"]:
        x, metadata = make_windows(processed, seconds, config["fs_hz"], config["window_stride_s"])
        np.savez_compressed(out / f"windows_{seconds}s.npz", X=x, slot_ids=dataset["slots"],
            session_id=np.array([r["session_id"] for r in metadata], dtype="U32"),
            trial=np.array([r["trial"] for r in metadata], dtype="U3"),
            manual_trial_reference_bpm=np.array([np.nan if r["manual_trial_reference_bpm"] is None else r["manual_trial_reference_bpm"] for r in metadata]),
            label_synchronized=np.zeros(len(metadata), dtype=bool))
        write_csv(out / f"windows_{seconds}s_manifest.csv", metadata)
        counts=Counter(r["trial"] for r in metadata)
        window_counts.extend({"trial":r["trial"]["name"],"window_seconds":seconds,"windows":counts[r["trial"]["name"]]} for r in processed)
    # These alternatives expose sensitivity; they never replace the 50 ms primary result.
    sensitivity = []
    for gap in (.05, .1, .25):
        results = processed if gap == config["max_gap_s"] else [process_trial(t, {**config,"max_gap_s":gap}) for t in dataset["trials"]]
        sensitivity.extend(r["record"] for r in results)
    records = [r["record"] for r in processed]
    report = {"run_sha256": digest, "configuration": config, "source_sha256": source_hashes,
              "input_sha256": dataset["hashes"], "common_slot_ids": dataset["slots"].tolist(),
              "trials": records, "window_counts": window_counts, "gap_sensitivity": sensitivity,
              "interpretation": "Spectral candidates are not validated HR predictions. Controls have no BPM. "
                 "Do not split overlapping windows randomly; five manually referenced seated trials are insufficient for accuracy validation."}
    write_json(out / "processing_report.json", report)
    write_csv(out / "trial_metrics.csv", records)
    write_csv(out / "gap_sensitivity.csv", sensitivity)
    write_csv(out / "window_counts.csv", window_counts)
    verify_inputs(dataset)
    return {"results": processed, "records": records, "window_counts": window_counts,
            "sensitivity": sensitivity, "out": out, "config": config, "report": report}
