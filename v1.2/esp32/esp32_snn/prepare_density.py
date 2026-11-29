import argparse
import json
from pathlib import Path

import numpy as np

from build_stm32_snn_selftest import golden_header
from export_mnist_snn_int8 import infer_integer


def main():
    parser = argparse.ArgumentParser(description="Generate exact-density ESP32 crossover inputs.")
    parser.add_argument("int8_weights", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with np.load(args.int8_weights, allow_pickle=False) as saved:
        model = {key: saved[key] if saved[key].ndim else saved[key].item() for key in saved.files}
    steps = model["steps"]
    features = model["hidden_weight"].shape[1]
    bits = steps * features
    rng = np.random.default_rng(20261125)
    levels = (95.0, 95.5, 96.0, 96.25, 96.5, 96.75, 97.0, 97.25, 97.5, 98.0, 99.0)
    names, vectors = [], []
    for target in levels:
        zeros = round(bits * (1 - target / 100))
        for layout in range(1, 4):
            pixels = np.ones(bits, dtype=np.uint8)
            pixels[rng.choice(bits, zeros, replace=False)] = 0
            vectors.append(pixels.reshape(steps, features))
            names.append(f"zeros-{zeros:04}-layout-{layout}")
    args.output.mkdir(parents=True, exist_ok=False)
    matrices = np.stack(vectors, axis=1)
    expected = infer_integer(matrices, model)
    cases = golden_header(args.output / "snn_golden.h", matrices, expected, range(len(names)), names)
    (args.output / "vectors.json").write_text(
        json.dumps({"firmware_selftest": {"cases": cases}, "bit_count": bits, "seed": 20261125},
                   indent=2) + "\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
