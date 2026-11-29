import argparse
import ctypes
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def round_away(values):
    return np.copysign(np.floor(np.abs(values) + 0.5), values).astype(np.int64)


def infer_integer(raster, model):
    currents = raster.astype(np.int64) @ model["hidden_weight"].T + model["hidden_bias"]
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


def result_hash(logits, spikes, membranes):
    payload = (logits.astype("<i4").tobytes() + spikes.astype("u1").tobytes()
               + membranes.astype("<i4").tobytes())
    result = 2166136261
    for byte in payload:
        result = ((result ^ byte) * 16777619) & 0xffffffff
    return result


def make_golden(inputs, expected, names):
    logits, traces, membranes = expected
    vectors = np.packbits(inputs, axis=2, bitorder="little").transpose(1, 0, 2)
    vectors = vectors.reshape(len(names), -1)
    hashes = [result_hash(logits[i], traces[:, i], membranes[i]) for i in range(len(names))]
    text = "\n".join([
        "#include <stdint.h>",
        f"#define GOLDEN_COUNT {len(names)}",
        f"#define GOLDEN_CLASSES {logits.shape[1]}",
        f"#define GOLDEN_STEPS {inputs.shape[0]}",
        f"#define GOLDEN_HIDDEN {membranes.shape[1]}",
        f"static const uint8_t golden_rasters[][ {vectors.shape[1]} ] = {c_initializer(vectors)};",
        "static const uint32_t golden_hashes[] = {" + ", ".join(f"{value}u" for value in hashes) + "};",
        "static const char *const golden_names[] = {" + ", ".join(json.dumps(name) for name in names) + "};",
    ]) + "\n"
    cases = [{"name": name, "hash": digest, "input_spike_rate": float(inputs[:, i].mean()),
              "zero_bits": int(inputs[:, i].size - inputs[:, i].sum())}
             for i, (name, digest) in enumerate(zip(names, hashes))]
    return text, vectors, cases


def verify_native(compiler, weights, kernel, work, inputs, expected):
    dll = work / "event_snn.dll"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared",
                    "-I", str(weights), str(kernel),
                    "-o", str(dll)], check=True)
    library = ctypes.CDLL(str(dll))
    logits, trace, membrane = expected
    packed = np.packbits(inputs, axis=2, bitorder="little").transpose(1, 0, 2).copy()
    argtypes = [np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS"),
                np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")]
    try:
        for engine in ("mnist_snn_int8_infer", "mnist_snn_int8_sparse"):
            infer = getattr(library, engine)
            infer.argtypes = argtypes
            infer.restype = None
            for i, raster in enumerate(packed):
                actual_logits = np.empty(logits.shape[1:], dtype=np.int32)
                actual_trace = np.empty((trace.shape[0], trace.shape[2]), dtype=np.uint8)
                actual_membrane = np.empty(membrane.shape[1:], dtype=np.int32)
                infer(raster, actual_logits, actual_trace, actual_membrane)
                np.testing.assert_array_equal(actual_logits, logits[i], err_msg=f"{engine} logits {i}")
                np.testing.assert_array_equal(actual_trace, trace[:, i], err_msg=f"{engine} spikes {i}")
                np.testing.assert_array_equal(actual_membrane, membrane[i], err_msg=f"{engine} membrane {i}")
    finally:
        import _ctypes
        _ctypes.FreeLibrary(library._handle)


def prepare_dataset(name, args, template):
    dataset = name.lower().replace("-", "")
    cache = args.data_root / f"{dataset}_T25"
    quantized = args.artifacts / f"{dataset}_int8"
    prior = args.artifacts / f"stm32_{dataset}_benchmark"
    meta = json.loads((cache / "test_metadata.json").read_text(encoding="utf-8"))
    labels = np.load(cache / "test_labels.npy")
    rng = np.random.default_rng(42)
    selected = np.concatenate([
        rng.choice(np.flatnonzero(labels == c), size=20 // meta["classes"], replace=False)
        for c in range(meta["classes"])
    ])
    names = [f"{meta['dataset']}-{i:02}" for i in range(len(selected))]
    packed = np.load(cache / "test_rasters.npy", mmap_mode="r")[selected]
    inputs = np.unpackbits(packed, axis=-1, count=meta["channels"], bitorder="little").transpose(1, 0, 2)
    with np.load(quantized / "snn" / "model.npz", allow_pickle=False) as archive:
        model = {key: archive[key] if archive[key].ndim else archive[key].item() for key in archive.files}
    assert model["steps"] == inputs.shape[0]
    expected = infer_integer(inputs, model)
    text, vectors, cases = make_golden(inputs, expected, names)
    old_text = (prior / "snn_golden.h").read_text(encoding="ascii")
    assert text == old_text, "Regenerated golden header differs from the measured STM32 header"
    old_report = json.loads((prior / "report.json").read_text(encoding="utf-8"))
    assert [case["name"] for case in cases] == [case["name"] for case in old_report["firmware_selftest"]["cases"]]
    assert [case["hash"] for case in cases] == [case["hash"] for case in old_report["firmware_selftest"]["cases"]]

    project = args.output / dataset
    if project.exists():
        shutil.rmtree(project)
    shutil.copytree(template, project)
    (project / "include" / "snn_golden.h").write_text(text, encoding="ascii")
    shutil.copyfile(quantized / "snn" / "mnist_snn_int8_weights.h", project / "include" / "mnist_snn_int8_weights.h")
    shutil.copyfile(args.artifacts / "mnist_snn_int8.c", project / "src" / "mnist_snn_int8.c")
    counts = np.load(cache / "test_counts.npy", mmap_mode="r")[selected]
    np.testing.assert_array_equal(inputs.sum(axis=0), counts)
    with TemporaryDirectory(dir=args.work) as temp:
        verify_native(args.compiler, (project / "include").resolve(), (project / "src" / "mnist_snn_int8.c").resolve(),
                      Path(temp).resolve(), inputs, expected)
    for i, case in enumerate(cases):
        case.update(test_index=int(selected[i]), label=int(labels[selected[i]]),
                    snn_prediction=int(np.argmax(expected[0][i])),
                    input_ones=int(inputs[:, i].sum()),
                    native_c_parity="PASS: logits, all hidden spikes, final membranes; dense and sparse")
    manifest = {
        "target": "ESP32-S3", "dataset": meta["dataset"], "clock_hz": 240000000,
        "data": meta, "selection": "Seed 42, equal sample count per class; identical to STM32 benchmark",
        "input_semantics": "Binary event-raster occupancy; input_ones/(T*channels), not raw event count",
        "firmware_selftest": {"serial": "UART0, 115200 8N1", "repeat_command": "R", "cases": cases},
        "weights_sha256": hashlib.sha256((quantized / "snn" / "mnist_snn_int8_weights.h").read_bytes()).hexdigest(),
        "kernel_sha256": hashlib.sha256((project / "src" / "mnist_snn_int8.c").read_bytes()).hexdigest(),
        "golden_sha256": hashlib.sha256((project / "include" / "snn_golden.h").read_bytes()).hexdigest(),
    }
    (project / "vectors.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{meta['dataset']}: 20 STM32 golden inputs regenerated; host dense/sparse parity PASS; "
          f"raster mean={np.mean([case['input_spike_rate'] for case in cases]):.6%}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--compiler", default="gcc")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.work.mkdir(parents=True, exist_ok=True)
    for name in ("SHD", "N-MNIST"):
        prepare_dataset(name, args, args.template)


if __name__ == "__main__":
    main()
