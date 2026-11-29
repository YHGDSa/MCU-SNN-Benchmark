import argparse
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from build_stm32_snn_selftest import crossover_cases, golden_header, rasters
from export_mnist_snn_int8 import infer_integer, verify_c


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mnist", type=Path)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    project = Path(__file__).resolve().parent
    weights = args.artifacts / "mnist_snn_int8"
    with np.load(weights / "mnist_snn_int8.npz", allow_pickle=False) as saved:
        model = {key: saved[key] if saved[key].ndim else saved[key].item() for key in saved.files}
    main, densities = rasters(args.mnist, model["steps"])
    indices = list(range(16)) + [256 + i * 4 for i in range(len(densities))] + [main.shape[1] - 4]
    fine, names = crossover_cases(model["steps"], main.shape[2])
    coarse_names = [f"mnist-{i:02}" for i in range(16)]
    coarse_names += [f"bernoulli-{density:.1%}" for density in densities] + ["all-zero"]
    inputs = np.concatenate((main[:, indices], fine), axis=1)
    names = coarse_names + names
    expected = infer_integer(inputs, model)
    (project / "include").mkdir(exist_ok=True)
    manifest = golden_header(project / "include" / "snn_golden.h", inputs, expected,
                             range(len(names)), names)
    packed = np.packbits(inputs, axis=2, bitorder="little").transpose(1, 0, 2)
    packed = packed.reshape(len(names), -1)
    references = {}
    for folder in ("stm32_snn_selftest", "stm32_three_engine", "stm32_snn_crossover"):
        prior_dir = args.artifacts / folder
        report = json.loads((prior_dir / "report.json").read_text(encoding="utf-8"))
        cases = report["firmware_selftest"]["cases"]
        source = (prior_dir / "snn_golden.h").read_text(encoding="ascii")
        initializer = source.split("golden_rasters", 1)[1].split("= {", 1)[1].split("};", 1)[0]
        prior_pack = np.asarray(re.findall(r"\d+", initializer), dtype=np.uint8).reshape(len(cases), -1)
        for case, raster in zip(cases, prior_pack):
            references[case["name"]] = case, raster
    for row, raster in zip(manifest, packed):
        prior, prior_raster = references[row["name"]]
        if row["hash"] != prior["hash"] or row["input_spike_rate"] != prior["input_spike_rate"]:
            raise ValueError(f"ESP32 input differs from the corresponding STM32 golden: {row['name']}")
        np.testing.assert_array_equal(raster, prior_raster, err_msg=row["name"])
    with TemporaryDirectory(dir=args.work) as temp:
        verify_c("gcc", weights.resolve(), Path(temp).resolve(), inputs, expected,
                 engines=("mnist_snn_int8_infer", "mnist_snn_int8_sparse"))
    shutil.copyfile(weights / "mnist_snn_int8_weights.h", project / "include" / "mnist_snn_int8_weights.h")
    shutil.copyfile(args.artifacts / "mnist_snn_int8.c", project / "src" / "mnist_snn_int8.c")
    (project / "vectors.json").write_text(json.dumps({
        "firmware_selftest": {"cases": manifest}, "bit_count": inputs.shape[0] * inputs.shape[2],
        "reference": "Every packed raster is byte-identical to a measured STM32 input",
    }, indent=2) + "\n", encoding="utf-8")
    print(f"{len(manifest)} STM32 golden vectors matched and checked against native C.")


if __name__ == "__main__":
    main()
