import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from build_stm32_snn_selftest import SOURCE, cross_build, golden_header, invoke
from export_mnist_snn_int8 import infer_integer


def main():
    parser = argparse.ArgumentParser(description="Build an SHD or N-MNIST STM32 three-engine benchmark.")
    for name in ("cache", "quantized", "lab", "arm_gcc", "tf_python", "ai_root", "output", "work"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    meta = json.loads((args.cache / "test_metadata.json").read_text(encoding="utf-8"))
    features = meta["channels"]
    n_cls = meta["classes"]
    labels = np.load(args.cache / "test_labels.npy")
    rng = np.random.default_rng(42)
    selected = np.concatenate([
        rng.choice(np.flatnonzero(labels == c), size=20 // n_cls, replace=False) for c in range(n_cls)
    ])
    names = [f"{meta['dataset']}-{i:02}" for i in range(len(selected))]
    packed = np.load(args.cache / "test_rasters.npy", mmap_mode="r")[selected]
    inputs = np.unpackbits(packed, axis=-1, count=features, bitorder="little").transpose(1, 0, 2)
    snn_dir, ann_dir = args.quantized / "snn", args.quantized / "ann"
    with np.load(snn_dir / "model.npz", allow_pickle=False) as archive:
        snn = {key: archive[key] if archive[key].ndim else archive[key].item() for key in archive.files}
    expected = infer_integer(inputs, snn)
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    cases = golden_header(output / "snn_golden.h", inputs, expected, range(len(selected)), names)
    with TemporaryDirectory(dir=args.work.resolve()) as temp:
        counts_path = Path(temp) / "counts.npy"
        counts = np.load(args.cache / "test_counts.npy", mmap_mode="r")[selected]
        np.testing.assert_array_equal(inputs.sum(axis=0), counts)
        np.save(counts_path, counts, allow_pickle=False)
        output_text = invoke([args.tf_python, SOURCE / "generate_ann_board_vectors.py",
                              ann_dir / "model.tflite", counts_path, output / "ann_golden.h",
                              "--event-metrics", ann_dir / "metrics.json"])
        ann_scores = json.loads(output_text.splitlines()[-1])
    for i, row in enumerate(cases):
        hash_value = 2166136261
        for byte in np.asarray(ann_scores[i], dtype=np.int8).tobytes():
            hash_value = ((hash_value ^ byte) * 16777619) & 0xffffffff
        row.update(ann_hash=hash_value, test_index=int(selected[i]), label=int(labels[selected[i]]),
                   ann_prediction=int(np.argmax(ann_scores[i])), snn_prediction=int(np.argmax(expected[0][i])))
    build = cross_build(args.arm_gcc, args.lab.resolve(), output, args.work.resolve(),
                        alternate=True, ai_root=args.ai_root.resolve(),
                        weights_dir=snn_dir.resolve(), ann_dir=(ann_dir / "xcube_ai").resolve(),
                        stack_reserve=8192)
    report = {"target": "STM32F407VGT6", "dataset": meta["dataset"], "data": meta,
              "stack_reserved_bytes": 8192, "selection": "Seed 42, equal sample count per class",
              "firmware_selftest": {"serial": "USART1 PA9 TX / PA10 RX, 115200 8N1",
                                    "repeat_command": "R", "cases": cases},
              "cross_build": build}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(build["section_sizes"])


if __name__ == "__main__":
    main()
