import argparse
import ctypes
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from torch.nn import functional as F

from convert_mnist_snn import BATCH_SIZE, snn_logits
from train_mnist_baseline import load_split


def round_away(values):
    return np.copysign(np.floor(np.abs(values) + 0.5), values).astype(np.int64)


def quantize_weight(tensor):
    weights = tensor.numpy().astype(np.float64)
    scale = float(np.abs(weights).max()) / 127
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Expected finite weights with a positive maximum magnitude")
    return round_away(weights / scale).clip(-127, 127).astype(np.int8), scale


def quantize(model):
    weights = model["weights"]
    hidden_weight, hidden_scale = quantize_weight(weights["0.weight"])
    output_weight, output_scale = quantize_weight(weights["2.weight"])
    steps = model["steps"]
    logit_scale = output_scale * model["threshold"] / steps
    parameters = {
        "hidden_weight": hidden_weight,
        "hidden_bias": round_away(weights["0.bias"].numpy().astype(np.float64) / hidden_scale),
        "output_weight": output_weight,
        "output_bias": round_away(weights["2.bias"].numpy().astype(np.float64) / logit_scale),
        "threshold": int(round_away(model["threshold"] / hidden_scale)),
        "beta_q15": int(round_away(model["beta"] * 32768)),
        "steps": steps,
    }
    return parameters, {"hidden_unit": hidden_scale, "output_weight": output_scale, "logit": logit_scale}


def verify_bounds(model):
    current = np.abs(model["hidden_weight"].astype(np.int64)).sum(1) + np.abs(model["hidden_bias"])
    hidden_bound = int(current.max())
    membrane_bound = model["steps"] * (hidden_bound + model["threshold"])
    output_bound = int((model["steps"] * np.abs(model["output_weight"].astype(np.int64)).sum(1)
                        + np.abs(model["output_bias"])).max())
    if not (0 < model["threshold"] and 0 <= model["beta_q15"] <= 32768):
        raise ValueError("Threshold or decay is outside the supported range")
    if membrane_bound > np.iinfo(np.int32).max or max(hidden_bound, output_bound) >= 2**24:
        raise ValueError("Fixed-point values exceed the verified accumulator bounds")
    return {"hidden_current_abs": hidden_bound, "membrane_abs": membrane_bound, "logit_abs": output_bound}


def integer_state(currents, model):
    batch, hidden = currents.shape[1:]
    membrane = np.zeros((batch, hidden), dtype=np.int64)
    trace = np.empty(currents.shape, dtype=np.uint8)
    for step, current in enumerate(currents):
        product = membrane * model["beta_q15"]
        decayed = np.sign(product) * ((np.abs(product) + 16384) // 32768)
        updated = decayed + current
        fired = updated >= model["threshold"]
        membrane = updated - fired * model["threshold"]
        trace[step] = fired
    return trace, membrane


def infer_integer(raster, model):
    # Strict integer implementation used for cross-language verification.
    currents = raster.astype(np.int64) @ model["hidden_weight"].T + model["hidden_bias"]
    trace, membrane = integer_state(currents, model)
    logits = trace.sum(axis=0, dtype=np.int64) @ model["output_weight"].T + model["output_bias"]
    return logits, trace, membrane


def c_initializer(array):
    if array.ndim == 1:
        return "{ " + ", ".join(map(str, array.tolist())) + " }"
    rows = []
    for row in array:
        chunks = [", ".join(map(str, row[i:i + 24].tolist())) for i in range(0, row.size, 24)]
        rows.append("    {\n        " + ",\n        ".join(chunks) + "\n    }")
    return "{\n" + ",\n".join(rows) + "\n}"


def write_header(path, model):
    hidden, inputs = model["hidden_weight"].shape
    outputs = model["output_weight"].shape[0]
    definitions = {
        "STEPS": model["steps"], "INPUTS": inputs, "HIDDEN": hidden, "OUTPUTS": outputs,
        "BETA_Q15": model["beta_q15"], "THRESHOLD": model["threshold"],
    }
    lines = ["#ifndef MNIST_SNN_INT8_WEIGHTS_H", "#define MNIST_SNN_INT8_WEIGHTS_H",
             "#include <stdint.h>", ""]
    lines.extend(f"#define SNN_{name} {value}" for name, value in definitions.items())
    for name in ("hidden_weight", "hidden_bias", "output_weight", "output_bias"):
        array = model[name]
        c_type = "int8_t" if name.endswith("weight") else "int32_t"
        dimensions = "".join(f"[{size}]" for size in array.shape)
        lines.append(f"\nstatic const {c_type} snn_{name}{dimensions} = {c_initializer(array)};")
    path.write_text("\n".join(lines) + "\n\n#endif\n", encoding="ascii")


def verify_c(compiler, output_dir, work_dir, raster, expected,
             engines=("mnist_snn_int8_infer",)):
    source = Path(__file__).with_name("mnist_snn_int8.c")
    with TemporaryDirectory(dir=work_dir) as temp:
        dll = Path(temp) / "mnist_snn_int8.dll"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared",
                        "-I", str(output_dir), str(source), "-o", str(dll)], check=True)
        library = ctypes.CDLL(str(dll))
        try:
            argtypes = [
                np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS"),
            ]
            logits, trace, membrane = expected
            packed = np.packbits(raster, axis=2, bitorder="little").transpose(1, 0, 2).copy()
            c_logits = np.empty(logits.shape[1:], dtype=np.int32)
            c_trace = np.empty((trace.shape[0], trace.shape[2]), dtype=np.uint8)
            c_membrane = np.empty(membrane.shape[1:], dtype=np.int32)
            for engine in engines:
                infer = getattr(library, engine)
                infer.argtypes = argtypes
                infer.restype = None
                for i, sample in enumerate(packed):
                    infer(sample, c_logits, c_trace, c_membrane)
                    np.testing.assert_array_equal(c_logits, logits[i], err_msg=f"{engine} logits, sample {i}")
                    np.testing.assert_array_equal(c_trace, trace[:, i], err_msg=f"{engine} spikes, sample {i}")
                    np.testing.assert_array_equal(c_membrane, membrane[i], err_msg=f"{engine} membrane, sample {i}")
        finally:
            # Release the Windows DLL before its temporary directory is removed.
            import _ctypes
            _ctypes.FreeLibrary(library._handle)


@torch.inference_mode()
def evaluate_test(x, y, float_model, model, seed, compiler, output_dir, work_dir):
    weights = float_model["weights"]
    hidden_weight, hidden_bias, output_weight, output_bias = (
        torch.from_numpy(model[name]).float()
        for name in ("hidden_weight", "hidden_bias", "output_weight", "output_bias")
    )
    generator = torch.Generator().manual_seed(seed)
    float_correct = integer_correct = equal_predictions = hidden_spikes = 0
    parity_count = 128
    for i, (images, labels) in enumerate(zip(x.split(BATCH_SIZE), y.split(BATCH_SIZE))):
        raster = torch.rand((model["steps"], *images.shape), generator=generator) < images
        float_currents = F.linear(raster.float(), weights["0.weight"], weights["0.bias"])
        float_logits, _ = snn_logits(float_currents, float_model["beta"], float_model["threshold"],
                                     weights["2.weight"], weights["2.bias"])
        # Bounds prove every integer product and partial sum is exact in binary32.
        # Use the optimized linear kernel for the full dataset and verify it below.
        currents = F.linear(raster.float(), hidden_weight, hidden_bias).numpy().astype(np.int64)
        trace, membrane = integer_state(currents, model)
        counts = torch.from_numpy(trace.sum(axis=0, dtype=np.int32)).float()
        integer_logits = F.linear(counts, output_weight, output_bias)
        if i == 0:
            sample_rasters = raster[:, :parity_count].numpy()
            boundary_rasters = np.zeros((model["steps"], 2, raster.shape[2]), dtype=bool)
            boundary_rasters[:, 1] = True
            parity_raster = np.concatenate((sample_rasters, boundary_rasters), axis=1)
            expected = infer_integer(parity_raster, model)
            np.testing.assert_array_equal(expected[0][:parity_count], integer_logits[:parity_count])
            np.testing.assert_array_equal(expected[1][:, :parity_count], trace[:, :parity_count])
            np.testing.assert_array_equal(expected[2][:parity_count], membrane[:parity_count])
            verify_c(compiler, output_dir, work_dir, parity_raster, expected)
            print(f"Python integer and host C matched on {parity_raster.shape[1]} packed rasters.", flush=True)
        float_predictions = float_logits.argmax(1)
        integer_predictions = integer_logits.argmax(1)
        float_correct += int(float_predictions.eq(labels).sum())
        integer_correct += int(integer_predictions.eq(labels).sum())
        equal_predictions += int(float_predictions.eq(integer_predictions).sum())
        hidden_spikes += int(trace.sum())
    return {
        "count": len(y), "float_correct": float_correct, "int8_correct": integer_correct,
        "float_accuracy": float_correct / len(y), "int8_accuracy": integer_correct / len(y),
        "prediction_agreement": equal_predictions / len(y),
        "int8_hidden_spike_rate": hidden_spikes / (model["steps"] * len(y) * hidden_weight.shape[0]),
        "python_c_parity_mnist_rasters": parity_count, "python_c_parity_boundary_rasters": 2,
        "python_c_parity_fields": ["integer logits", "all hidden spikes", "final hidden membranes"],
    }


def main():
    parser = argparse.ArgumentParser(description="Export and verify a draft MNIST INT8 SNN.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("float_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("work_dir", type=Path)
    parser.add_argument("--compiler", default="gcc")
    args = parser.parse_args()
    torch.set_num_threads(4)
    source = args.float_dir / "mnist_snn_float.pt"
    prior = json.loads((args.float_dir / "metrics.json").read_text(encoding="utf-8"))
    dataset_hash = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if dataset_hash != prior["dataset_sha256"]:
        raise ValueError("MNIST differs from the float SNN evaluation dataset")
    float_model = torch.load(source, map_location="cpu", weights_only=True)
    if float_model["steps"] != prior["steps"] or BATCH_SIZE != prior["encoding_batch_size"]:
        raise ValueError("Raster settings differ from the float SNN evaluation")
    model, scales = quantize(float_model)
    bounds = verify_bounds(model)

    args.output_dir.mkdir(parents=True, exist_ok=False)
    write_header(args.output_dir / "mnist_snn_int8_weights.h", model)
    archive_path = args.output_dir / "mnist_snn_int8.npz"
    np.savez_compressed(archive_path, **model)
    with np.load(archive_path, allow_pickle=False) as archive:
        restored = {key: archive[key] if archive[key].ndim else archive[key].item() for key in archive.files}
    for key, value in model.items():
        np.testing.assert_array_equal(value, restored[key], err_msg=key)

    with np.load(args.dataset, allow_pickle=False) as data:
        x, y = load_split(data, "test")
    results = evaluate_test(x, y, float_model, restored, prior["encoding_seeds"]["test"], args.compiler,
                            args.output_dir.resolve(), args.work_dir.resolve())
    if results["float_correct"] != prior["snn_test"]["correct"]:
        raise RuntimeError("Float baseline did not reproduce on the existing test raster seed")
    metrics = {
        "status": "Draft host implementation",
        "dataset_sha256": dataset_hash,
        "float_checkpoint_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "steps": restored["steps"],
        "weight_quantization": "Symmetric per-tensor signed INT8 [-127, 127], zero point 0",
        "rounding": "Round to nearest with ties away from zero",
        "input_layout": "Time major, 98 bytes per step, pixel 0 in first byte least significant bit",
        "membrane_format": "Signed int32 in hidden weight-scale units, arbitrary real scale",
        "decay": "Signed multiply in int64, then divide by 32768 with specified rounding",
        "neuron_update": "Decay, add current including bias, compare >= threshold, subtract threshold once",
        "readout": "Signed int32 dot product over hidden spike counts plus output bias",
        "bias_units": "Hidden bias uses hidden_unit, output bias uses logit, both applied in integer units",
        "beta_q15": restored["beta_q15"],
        "threshold": restored["threshold"],
        "scales": scales,
        "verified_abs_bounds": bounds,
        "test": results,
    }
    (args.output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Float {results['float_accuracy']:.2%} | INT8 {results['int8_accuracy']:.2%} | "
          f"prediction agreement {results['prediction_agreement']:.2%}", flush=True)


if __name__ == "__main__":
    main()
