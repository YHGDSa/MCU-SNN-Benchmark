#!/usr/bin/env python3
"""Generate full official-test SHD/N-MNIST T-prefix accuracy evidence (no board access)."""
import csv
import hashlib
import json
import math
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
TIER2 = ROOT / "acceptance" / "tier2"
OUT = TIER2 / "a4_full_accuracy"
RESULTS = OUT / "results"
WORK = OUT / "work"
CODEX = Path(r"<local-path>")
RAW_ZIP = CODEX / "outputs" / "CIE6053_原始数据集.zip"
CACHE_ROOT = CODEX / "work" / "event_datasets"
ARTIFACTS = ROOT / "handoff" / "artifacts"
PROTOCOL = ROOT / "acceptance" / "phase1" / "protocol_v1.1.json"
PHASE1_RECONSTRUCTION = ROOT / "acceptance" / "phase1" / "data_reconstruction.json"
VALIDATOR = OUT / "validate_a4_full_accuracy.py"
STEPS = (4, 8, 16, 25)
BATCH = 128
SPECS = {
    "shd": {"samples": 2264, "channels": 700, "classes": 20, "window": 1.4,
            "raw_events": 18631462, "last": 1.169921875,
            "member": "data/shd/shd_test.h5.gz",
            "raw_sha256": "bfd3d30d08a1eab1e9549f1b7f08d36044f38efa260f32241bafdf6e42bd2326",
            "raw_md5": "3062a80ec0c5719404d5b02e166543b1", "cache": "shd_T25"},
    "nmnist": {"samples": 10000, "channels": 2312, "classes": 10, "window": 0.35,
               "raw_events": 42036067, "last": 0.33604,
               "member": "data/nmnist/test.zip",
               "raw_sha256": "6ecfd5d85dbb49a631961d8dc3101871c5be53e645004ee34064f6557d169f09",
               "raw_md5": "69ca8762b2fe404d9b9bad1103e97832", "cache": "nmnist_T25"},
}

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fnv1a(payload):
    value = 2166136261
    for byte in payload:
        value = ((value ^ int(byte)) * 16777619) & 0xFFFFFFFF
    return value


def file_record(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size}


def archive_member_record(member):
    digest = hashlib.sha256()
    size = 0
    with zipfile.ZipFile(RAW_ZIP) as archive, archive.open(member) as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return {"path": f"{RAW_ZIP}::{member}", "sha256": digest.hexdigest(), "bytes": size}


def dump_json(path, value):
    def default(item):
        if isinstance(item, np.generic):
            return item.item()
        if isinstance(item, np.ndarray):
            return item.tolist()
        raise TypeError(type(item).__name__)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=default) + "\n", encoding="utf-8")


def quantile_summary(values):
    values = np.asarray(values, dtype=np.float64)
    return {"min": float(values.min()), "p05": float(np.quantile(values, 0.05)),
            "median": float(np.quantile(values, 0.50)), "p95": float(np.quantile(values, 0.95)),
            "max": float(values.max()), "mean": float(values.mean())}


def load_inputs(name, spec, reconstruction):
    cache = CACHE_ROOT / spec["cache"]
    metadata = json.loads((cache / "test_metadata.json").read_text(encoding="utf-8"))
    rasters = np.load(cache / "test_rasters.npy", mmap_mode="r", allow_pickle=False)
    counts = np.load(cache / "test_counts.npy", mmap_mode="r", allow_pickle=False)
    labels = np.load(cache / "test_labels.npy", mmap_mode="r", allow_pickle=False)
    channels = spec["channels"]
    expected_shapes = ((spec["samples"], 25, (channels + 7) // 8),
                       (spec["samples"], channels), (spec["samples"],))
    if (rasters.shape, counts.shape, labels.shape) != expected_shapes:
        raise ValueError(f"Unexpected full-test cache shapes for {name}")
    if (rasters.dtype, counts.dtype, labels.dtype) != (np.uint8, np.uint8, np.uint8):
        raise ValueError(f"Unexpected full-test cache dtypes for {name}")
    expected_meta = {"dataset": name, "split": "test", "samples": spec["samples"],
                     "raw_events": spec["raw_events"], "steps": 25, "window_seconds": spec["window"],
                     "channels": channels, "classes": spec["classes"],
                     "last_event_seconds": spec["last"], "source_md5": spec["raw_md5"]}
    if any(metadata.get(key) != value for key, value in expected_meta.items()):
        raise ValueError(f"Cache metadata identity mismatch for {name}")
    upstream = reconstruction["datasets"][name]
    if upstream["status"] != "PASS" or upstream["raw_reconstruction"]["status"] != "PASS":
        raise ValueError(f"Phase 1 full raw reconstruction is not PASS for {name}")
    if not all(upstream["raw_reconstruction"]["checks"].values()):
        raise ValueError(f"Phase 1 raw reconstruction checks failed for {name}")
    raw = archive_member_record(spec["member"])
    if raw["sha256"] != spec["raw_sha256"]:
        raise ValueError(f"Official test member hash mismatch for {name}")
    occupied25 = np.empty(spec["samples"], dtype=np.int64)
    for start in range(0, spec["samples"], BATCH):
        end = min(start + BATCH, spec["samples"])
        bits = np.unpackbits(np.asarray(rasters[start:end]), axis=-1, count=channels, bitorder="little")
        if not np.array_equal(bits.sum(axis=1, dtype=np.int32), counts[start:end]):
            raise ValueError(f"Full-test counts differ from packed raster for {name} at {start}")
        occupied25[start:end] = bits.sum(axis=(1, 2), dtype=np.int64)
    if int(occupied25.sum()) != upstream["cache"]["occupied_cells"]:
        raise ValueError(f"Full-test occupied total differs from Phase 1 for {name}")
    profile = json.loads((ARTIFACTS / "event_dataset_profiles" / f"{name}_test_summary.json").read_text(encoding="utf-8"))
    if profile["split"] != "official test" or profile["samples"] != spec["samples"] or profile["source_sha256"] != raw["sha256"]:
        raise ValueError(f"Official split profile identity mismatch for {name}")
    sources = {"raw_test_member": raw, "cache_metadata": file_record(cache / "test_metadata.json"),
               "cache_rasters": file_record(cache / "test_rasters.npy"),
               "cache_counts": file_record(cache / "test_counts.npy"),
               "cache_labels": file_record(cache / "test_labels.npy"),
               "profile_summary": file_record(ARTIFACTS / "event_dataset_profiles" / f"{name}_test_summary.json"),
               "phase1_raw_reconstruction": file_record(PHASE1_RECONSTRUCTION)}
    identity = {"dataset": name, "split": "official test", "sample_count": spec["samples"],
                "channels": channels, "classes": spec["classes"], "window_seconds": spec["window"],
                "raw_events": spec["raw_events"], "raw_member": raw, "cache": str(cache.resolve()),
                "phase1_full_raw_reconstruction": "PASS", "selection": "NONE: complete official test split",
                "label_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(labels, return_counts=True))}}
    return rasters, counts, labels, sources, identity


def load_model(name):
    base = ARTIFACTS / f"{name}_int8"
    model_path = base / "snn" / "model.npz"
    tflite = base / "ann" / "model.tflite"
    ann_metrics_path = base / "ann" / "metrics.json"
    snn_metrics_path = base / "snn" / "metrics.json"
    with np.load(model_path, allow_pickle=False) as archive:
        model = {key: archive[key] if archive[key].ndim else archive[key].item() for key in archive.files}
    ann_metrics = json.loads(ann_metrics_path.read_text(encoding="utf-8"))
    snn_metrics = json.loads(snn_metrics_path.read_text(encoding="utf-8"))
    if ann_metrics["tflite_sha256"] != sha256(tflite):
        raise ValueError(f"ANN metrics/model hash mismatch for {name}")
    spec = SPECS[name]
    if int(model["steps"]) != 25 or int(model["beta_q15"]) != snn_metrics["beta_q15"] or int(model["threshold"]) != snn_metrics["threshold"]:
        raise ValueError(f"Frozen SNN parameters differ from metrics for {name}")
    if model["hidden_weight"].shape != (64, spec["channels"]) or model["output_weight"].shape != (spec["classes"], 64):
        raise ValueError(f"Frozen SNN dimensions differ for {name}")
    sources = {"snn_model": file_record(model_path),
               "snn_weights_header": file_record(base / "snn" / "mnist_snn_int8_weights.h"),
               "snn_metrics": file_record(snn_metrics_path), "ann_tflite": file_record(tflite),
               "ann_metrics": file_record(ann_metrics_path),
               "common_snn_kernel": file_record(ARTIFACTS / "mnist_snn_int8.c")}
    quantization = {"ann_input_scale": float(ann_metrics["input_scale"]),
                    "ann_input_zero": int(ann_metrics["input_zero"]),
                    "ann_output_quantization": ann_metrics["output_quantization"],
                    "ann_t25_input_lut": ann_metrics["input_lut"],
                    "snn_beta_q15": int(model["beta_q15"]), "snn_threshold": int(model["threshold"]),
                    "snn_weight_zero_point": 0,
                    "snn_accumulator_semantics": "int32 currents/membrane/logits; int64 decay product"}
    return model, ann_metrics, snn_metrics, tflite, sources, quantization


def make_ann_lut(steps, metrics):
    scale, zero = float(metrics["input_scale"]), int(metrics["input_zero"])
    lut = np.clip(np.rint(np.arange(steps + 1, dtype=np.float64) / steps / scale) + zero, -128, 127).astype(np.int8)
    if steps == 25 and lut.tolist() != metrics["input_lut"]:
        raise ValueError("T=25 ANN LUT differs from frozen metrics")
    return lut


def snn_batch(raster, model):
    batch, total_steps, channels = raster.shape
    hidden = int(model["hidden_weight"].shape[0])
    classes = int(model["output_weight"].shape[0])
    weight = model["hidden_weight"].astype(np.int32)
    bias = model["hidden_bias"].astype(np.int32)
    theoretical = channels * 127 + int(np.max(np.abs(bias)))
    if theoretical > np.iinfo(np.int32).max:
        raise ValueError("Theoretical current bound exceeds int32")
    currents = raster.astype(np.int32) @ weight.T + bias
    membrane = np.zeros((batch, hidden), dtype=np.int64)
    trace = np.zeros((batch, hidden), dtype=np.int64)
    spikes = np.zeros((batch, total_steps, hidden), dtype=np.uint8)
    checkpoints = {step - 1: j for j, step in enumerate(STEPS)}
    predictions = np.empty((batch, len(STEPS)), dtype=np.int16)
    hashes = np.empty((batch, len(STEPS)), dtype=np.uint32)
    logit_hashes = np.empty((batch, len(STEPS)), dtype=np.uint32)
    beta, threshold = int(model["beta_q15"]), int(model["threshold"])
    for step in range(total_steps):
        product = membrane * beta
        decayed = np.sign(product) * ((np.abs(product) + 16384) // 32768)
        updated = decayed + currents[:, step]
        fired = updated >= threshold
        membrane = updated - fired.astype(np.int64) * threshold
        spikes[:, step] = fired
        trace += fired
        if step in checkpoints:
            j = checkpoints[step]
            logits64 = trace @ model["output_weight"].astype(np.int64).T + model["output_bias"].astype(np.int64)
            if np.abs(logits64).max() > np.iinfo(np.int32).max:
                raise ValueError("SNN logit bound exceeds int32")
            logits = logits64.astype(np.int32)
            predictions[:, j] = logits.argmax(axis=1)
            for i in range(batch):
                logit_hashes[i, j] = fnv1a(logits[i].astype("<i4").tobytes())
                hashes[i, j] = fnv1a(logits[i].astype("<i4").tobytes()
                                     + spikes[i, :step + 1].tobytes()
                                     + membrane[i].astype("<i4").tobytes())
    return predictions, hashes, logit_hashes


def ann_runtime(tflite, inputs):
    import tensorflow as tf
    runner = tf.lite.Interpreter(model_path=str(tflite), num_threads=1)
    runner.allocate_tensors()
    inp, = runner.get_input_details()
    out, = runner.get_output_details()
    if inp["dtype"] != np.int8 or out["dtype"] != np.int8:
        raise ValueError("Expected signed INT8 ANN interface")
    outputs = np.empty((len(inputs), int(np.prod(out["shape"][1:]))), dtype=np.int8)
    for i, row in enumerate(inputs):
        runner.set_tensor(inp["index"], row.reshape(inp["shape"]))
        runner.invoke()
        outputs[i] = runner.get_tensor(out["index"]).reshape(-1)
    return outputs, {"input_shape": list(inp["shape"]), "output_shape": list(out["shape"]),
                     "input_quantization": [float(inp["quantization"][0]), int(inp["quantization"][1])],
                     "output_quantization": [float(out["quantization"][0]), int(out["quantization"][1])]}


def process_dataset(name, spec, rasters, counts, labels, model, ann_metrics, snn_metrics, tflite):
    n, channels, classes = spec["samples"], spec["channels"], spec["classes"]
    shape = (n, len(STEPS))
    arrays = {"test_index": np.arange(n, dtype=np.int32), "label": np.asarray(labels, dtype=np.uint8),
              "steps": np.tile(np.asarray(STEPS, dtype=np.uint8), (n, 1)),
              "occupied_cells": np.empty(shape, dtype=np.int64), "s": np.empty(shape, dtype=np.float64),
              "r": np.empty(shape, dtype=np.float64),
              "packed_prefix_sha256": np.empty(shape, dtype="S64"),
              "ann_input_sha256": np.empty(shape, dtype="S64"),
              "snn_prediction": np.empty(shape, dtype=np.int16),
              "snn_correct": np.empty(shape, dtype=bool),
              "snn_output_fnv1a": np.empty(shape, dtype=np.uint32),
              "snn_logits_fnv1a": np.empty(shape, dtype=np.uint32),
              "ann_prediction": np.empty(shape, dtype=np.int16),
              "ann_correct": np.empty(shape, dtype=bool),
              "ann_output_fnv1a": np.empty(shape, dtype=np.uint32)}
    luts = {step: make_ann_lut(step, ann_metrics) for step in STEPS}
    runtime_spec = None
    for start in range(0, n, BATCH):
        end = min(start + BATCH, n)
        packed = np.asarray(rasters[start:end])
        raster = np.unpackbits(packed, axis=-1, count=channels, bitorder="little")
        if not np.array_equal(raster.sum(axis=1, dtype=np.int32), counts[start:end]):
            raise ValueError(f"Counts/raster mismatch in batch {start}")
        snn_pred, snn_hash, snn_logit_hash = snn_batch(raster, model)
        arrays["snn_prediction"][start:end] = snn_pred
        arrays["snn_correct"][start:end] = snn_pred == labels[start:end, None]
        arrays["snn_output_fnv1a"][start:end] = snn_hash
        arrays["snn_logits_fnv1a"][start:end] = snn_logit_hash
        for j, step in enumerate(STEPS):
            prefix = raster[:, :step]
            occupied = prefix.sum(axis=(1, 2), dtype=np.int64)
            arrays["occupied_cells"][start:end, j] = occupied
            arrays["s"][start:end, j] = occupied / channels
            arrays["r"][start:end, j] = occupied / (step * channels)
            prefix_counts = prefix.sum(axis=1, dtype=np.int32)
            ann_inputs = luts[step][prefix_counts]
            ann_outputs, spec_now = ann_runtime(tflite, ann_inputs)
            if runtime_spec is None:
                runtime_spec = spec_now
            elif runtime_spec != spec_now:
                raise ValueError("ANN runtime interface changed between batches")
            ann_pred = ann_outputs.argmax(axis=1)
            arrays["ann_prediction"][start:end, j] = ann_pred
            arrays["ann_correct"][start:end, j] = ann_pred == labels[start:end]
            for i in range(end - start):
                arrays["packed_prefix_sha256"][start + i, j] = hashlib.sha256(
                    np.ascontiguousarray(packed[i, :step]).tobytes()).hexdigest().encode("ascii")
                arrays["ann_input_sha256"][start + i, j] = hashlib.sha256(
                    np.ascontiguousarray(ann_inputs[i]).tobytes()).hexdigest().encode("ascii")
                arrays["ann_output_fnv1a"][start + i, j] = fnv1a(ann_outputs[i].tobytes())
        print(f"{name}: full-test prefix inference {end:,}/{n:,}", flush=True)
    npz_path = RESULTS / f"{name}_full_prefix.npz"
    np.savez_compressed(npz_path, **arrays)
    csv_path = RESULTS / f"{name}_full_prefix.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["dataset", "test_index", "label", "steps", "occupied_cells", "s", "r",
                         "packed_prefix_sha256", "ann_input_sha256", "snn_prediction", "snn_correct",
                         "snn_output_fnv1a", "snn_logits_fnv1a", "ann_prediction", "ann_correct", "ann_output_fnv1a"])
        for i in range(n):
            for j, step in enumerate(STEPS):
                writer.writerow([name, i, int(labels[i]), step, int(arrays["occupied_cells"][i, j]),
                                 repr(float(arrays["s"][i, j])), repr(float(arrays["r"][i, j])),
                                 arrays["packed_prefix_sha256"][i, j].decode("ascii"),
                                 arrays["ann_input_sha256"][i, j].decode("ascii"),
                                 int(arrays["snn_prediction"][i, j]), bool(arrays["snn_correct"][i, j]),
                                 int(arrays["snn_output_fnv1a"][i, j]), int(arrays["snn_logits_fnv1a"][i, j]),
                                 int(arrays["ann_prediction"][i, j]), bool(arrays["ann_correct"][i, j]),
                                 int(arrays["ann_output_fnv1a"][i, j])])
    summary = {"dataset": name, "split": "official test", "total": n, "steps": {}, "runtime_spec": runtime_spec}
    for j, step in enumerate(STEPS):
        s_values, r_values = arrays["s"][:, j], arrays["r"][:, j]
        summary["steps"][str(step)] = {
            "snn": {"correct": int(arrays["snn_correct"][:, j].sum()), "total": n,
                    "accuracy": float(arrays["snn_correct"][:, j].mean())},
            "ann": {"correct": int(arrays["ann_correct"][:, j].sum()), "total": n,
                    "accuracy": float(arrays["ann_correct"][:, j].mean())},
            "occupied_cells": {"total": int(arrays["occupied_cells"][:, j].sum()),
                               "mean_per_sample": float(arrays["occupied_cells"][:, j].mean())},
            "s": quantile_summary(s_values), "r": quantile_summary(r_values),
            "s_definition": "occupied_cells/channels; may exceed 1 because a channel can occupy multiple time bins",
            "r_definition": "occupied_cells/(T*channels)"}
    t25 = summary["steps"]["25"]
    crosscheck = {"snn_expected_correct": int(snn_metrics["int8_correct"]),
                  "snn_observed_correct": t25["snn"]["correct"],
                  "ann_expected_correct": int(ann_metrics["int8_correct"]),
                  "ann_observed_correct": t25["ann"]["correct"],
                  "snn_match": t25["snn"]["correct"] == int(snn_metrics["int8_correct"]),
                  "ann_match": t25["ann"]["correct"] == int(ann_metrics["int8_correct"])}
    if not crosscheck["snn_match"] or not crosscheck["ann_match"]:
        raise ValueError(f"T=25 full-test metrics crosscheck failed for {name}: {crosscheck}")
    summary["t25_frozen_metrics_crosscheck"] = crosscheck
    summary_path = RESULTS / f"{name}_summary.json"
    dump_json(summary_path, summary)
    return arrays, summary, {"npz": file_record(npz_path), "csv": file_record(csv_path), "summary": file_record(summary_path)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    if protocol["t_scan_freeze_for_later_phases"]["steps"] != list(STEPS):
        raise ValueError("Protocol T scan differs from frozen A4 steps")
    reconstruction = json.loads(PHASE1_RECONSTRUCTION.read_text(encoding="utf-8"))
    datasets = {}
    combined = {"generated_at": datetime.now(timezone.utc).isoformat(), "datasets": {}}
    for name, spec in SPECS.items():
        print(f"Generating full official-test A4 results: {name}", flush=True)
        rasters, counts, labels, input_sources, identity = load_inputs(name, spec, reconstruction)
        model, ann_metrics, snn_metrics, tflite, model_sources, quantization = load_model(name)
        arrays, summary, files = process_dataset(name, spec, rasters, counts, labels, model, ann_metrics, snn_metrics, tflite)
        datasets[name] = {"identity": identity, "input_sources": input_sources, "model_sources": model_sources,
                          "quantization": quantization, "files": files, "summary": summary,
                          "case_count": spec["samples"] * len(STEPS),
                          "ann_input_semantics": ("Count-derived event-rate input: binary time/channel occupancy counts over the T-frame prefix, "
                                                  "divided by T, quantized with the frozen ANN input scale/zero point. This is not raw pixel input."),
                          "snn_method": "Batched int32 current accumulation (proven bound-safe), int64 membrane/decay/trace, checkpoints at T=4/8/16/25",
                          "ann_method": "Frozen TFLite CPU interpreter; count-derived prefix rates; argmax with first-index tie break"}
        combined["datasets"][name] = summary
    combined_path = RESULTS / "summary.json"
    dump_json(combined_path, combined)
    manifest = {"a4_id": "CIE6053-A4-FULL-OFFICIAL-TEST-2026-11-26", "version": "1.0.0",
                "generated_at": datetime.now(timezone.utc).isoformat(), "status": "PENDING_INDEPENDENT_VALIDATION",
                "scope": "Full official SHD/N-MNIST test splits; desktop accuracy and occupied-cell s/r only; no board access",
                "protocol": file_record(PROTOCOL), "generator": file_record(Path(__file__)),
                "validator": file_record(VALIDATOR), "steps": list(STEPS), "datasets": datasets,
                "combined_summary": file_record(combined_path),
                "totals": {"samples": 12264, "cases": 49056, "shd_samples": 2264, "nmnist_samples": 10000},
                "accuracy_interpretation": "Fixed frozen T=25 model and raster prefix; time-budget sensitivity, not retrained optimal accuracy per T",
                "independent_validation_report": "acceptance/tier2/a4_full_accuracy/validation_report.json",
                "a4_subgates": {"full_test_accuracy_desktop": "PENDING_INDEPENDENT_VALIDATION",
                                "board_timing": "PENDING_AUTHORIZATION_AND_MEASUREMENT",
                                "variable_t_firmware": "PENDING_BUILD_AND_BOARD_VALIDATION"},
                "limitations": ["No board timing or variable-T firmware execution is claimed.",
                                "SHD/N-MNIST ANN inputs are count-derived event rates, not original pixel images.",
                                "T=4/8/16 use the frozen compile-time T=25 weights and prefix rasters; they are not retrained models."],
                "board_access": "NONE"}
    dump_json(OUT / "manifest.json", manifest)
    print(json.dumps({"status": "PENDING_INDEPENDENT_VALIDATION", "samples": 12264, "cases": 49056,
                      "shd_t25": datasets["shd"]["summary"]["steps"]["25"],
                      "nmnist_t25": datasets["nmnist"]["summary"]["steps"]["25"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
