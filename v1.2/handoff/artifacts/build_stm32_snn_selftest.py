import argparse
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from export_mnist_snn_int8 import c_initializer, infer_integer, verify_bounds, verify_c


SOURCE = Path(__file__).resolve().parent


def rasters(dataset, steps):
    rng = np.random.default_rng(623)
    with np.load(dataset, allow_pickle=False) as data:
        images = data["x_test"]
        images = images[rng.choice(len(images), 256, replace=False)].reshape(256, 784) / 255
    mnist = rng.random((steps, *images.shape), dtype=np.float32) < images
    densities = (0.001, 0.01, 0.02, 0.04, 0.08, 0.13, 0.25, 0.50, 0.75)
    synthetic = rng.random((steps, len(densities) * 4, 784), dtype=np.float32)
    synthetic = synthetic < np.repeat(densities, 4)[None, :, None]
    boundaries = np.zeros((steps, 4, 784), dtype=bool)
    boundaries[:, 1] = True
    boundaries[[0, -1], 2] = True
    boundaries[::5, 3, ::7] = True
    return np.concatenate((mnist, synthetic, boundaries), axis=1), densities


def result_hash(logits, spikes, membranes):
    payload = (logits.astype("<i4").tobytes() + spikes.astype("u1").tobytes()
               + membranes.astype("<i4").tobytes())
    result = 2166136261
    for byte in payload:
        result = ((result ^ byte) * 16777619) & 0xffffffff
    return result


def selftest_cases(inputs, densities):
    indices = [0, 1, 2] + [256 + i * 4 for i in range(len(densities))]
    indices += list(range(inputs.shape[1] - 4, inputs.shape[1]))
    names = ["mnist-0", "mnist-1", "mnist-2"]
    names += [f"bernoulli-{density:.1%}" for density in densities]
    names += ["all-zero", "all-one", "first-last-burst", "periodic-burst"]
    return indices, names


def crossover_cases(steps, features):
    bits = steps * features
    rng = np.random.default_rng(20261124)
    cases = [(round(bits * (1 - rate)), 1) for rate in (0.75, 0.85, 0.95, 0.99, 0.998)]
    cases += [(zeros, 3) for zeros in (32, 20, 16, 12, 10, 9, 8, 7, 6, 4, 2)]
    cases.append((0, 1))
    names = []
    vectors = []
    for zeros, layouts in cases:
        for layout in range(1, layouts + 1):
            vector = np.ones(bits, dtype=bool)
            vector[rng.choice(bits, size=zeros, replace=False)] = False
            vectors.append(vector.reshape(steps, features))
            names.append(f"zeros-{zeros:04d}-layout-{layout}")
    return np.stack(vectors, axis=1), names


def ann_reference_cases(steps, features):
    rng = np.random.default_rng(20261125)
    levels = (36, 40, 44, 45, 46, 47, 48, 49, 50, 51, 52, 56, 64)
    names, vectors = [], []
    for spikes in levels:
        for layout in range(1, 4):
            vector = np.zeros(steps * features, dtype=bool)
            vector[rng.choice(vector.size, size=spikes, replace=False)] = True
            vectors.append(vector.reshape(steps, features))
            names.append(f"spikes-{spikes:03d}-layout-{layout}")
    return np.stack(vectors, axis=1), names


def golden_header(path, inputs, expected, indices, names):
    logits, traces, membranes = expected
    vectors = np.packbits(inputs[:, indices], axis=2, bitorder="little").transpose(1, 0, 2)
    vectors = vectors.reshape(len(indices), -1)
    hashes = [result_hash(logits[i], traces[:, i], membranes[i]) for i in indices]
    payload = [
        "#include <stdint.h>",
        f"#define GOLDEN_COUNT {len(indices)}",
        f"#define GOLDEN_CLASSES {logits.shape[1]}",
        f"#define GOLDEN_STEPS {inputs.shape[0]}",
        f"#define GOLDEN_HIDDEN {membranes.shape[1]}",
        f"static const uint8_t golden_rasters[][ {vectors.shape[1]} ] = {c_initializer(vectors)};",
        "static const uint32_t golden_hashes[] = {" + ", ".join(f"{value}u" for value in hashes) + "};",
        "static const char *const golden_names[] = {" + ", ".join(json.dumps(name) for name in names) + "};",
    ]
    path.write_text("\n".join(payload) + "\n", encoding="ascii")
    return [{"name": name, "hash": digest, "input_spike_rate": float(inputs[:, i].mean()),
             "zero_bits": int(inputs[:, i].size - inputs[:, i].sum())}
            for name, digest, i in zip(names, hashes, indices)]


def invoke(command):
    result = subprocess.run([str(arg) for arg in command], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited with {result.returncode}\n{result.stdout}")
    return result.stdout


def cross_build(arm_gcc, lab, output, work, alternate=False, ai_root=None,
                weights_dir=None, ann_dir=None, stack_reserve=None):
    core = lab / "Drivers" / "CMSIS"
    arm_gcc = arm_gcc.resolve()
    tools_dir = arm_gcc.parent
    cpu = ["-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard"]
    gcc_flags = [
        *cpu, "-O2", "-ffunction-sections", "-fdata-sections", "-fstack-usage",
        "-DSTM32F407xx", "-DHSE_VALUE=8000000", "-I", output,
        "-I", weights_dir or SOURCE / "mnist_snn_int8", "-I", core / "Include",
        "-I", core / "Device" / "ST" / "STM32F4xx" / "Include",
    ]
    if alternate:
        gcc_flags.append("-DSNN_ALTERNATING_ORDER")
    sources = [
        SOURCE / "stm32_snn_selftest.c", SOURCE / "mnist_snn_int8.c",
        lab / "Core" / "Src" / "system_stm32f4xx.c", lab / "startup_stm32f407xx.s",
    ]
    libs = []
    if ai_root:
        ann_dir = ann_dir or SOURCE / "mnist_ann_int8" / "xcube_ai"
        gcc_flags.extend(["-DSNN_WITH_ANN", "-I", ann_dir, "-I", ai_root / "Inc"])
        sources.extend(sorted(ann_dir.glob("*.c")))
        libs = [ai_root / "Lib" / "GCC" / "ARMCortexM4" / "NetworkRuntime810_CM4_GCC.a", "-lm"]
    elf = output / "stm32_snn_selftest.elf"
    binary = output / "stm32_snn_selftest.bin"
    with TemporaryDirectory(dir=work) as temp:
        temp = Path(temp)
        linker = lab / "STM32F407ZGTX_FLASH.ld"
        if stack_reserve is not None:
            custom = temp / linker.name
            text, replacements = re.subn(
                r"(?m)^_Min_Stack_Size\s*=\s*0x[0-9a-fA-F]+;",
                f"_Min_Stack_Size = 0x{stack_reserve:x};", linker.read_text(encoding="utf-8"),
            )
            if replacements != 1:
                raise ValueError("Could not update STM32 linker stack reservation")
            custom.write_text(text, encoding="utf-8")
            linker = custom
        objects = []
        for source in sources:
            obj = temp / source.with_suffix(".o").name
            invoke([arm_gcc, *gcc_flags, "-c", source, "-o", obj])
            objects.append(obj)
        link = invoke([
            arm_gcc, *cpu, "--specs=nano.specs", "--specs=nosys.specs",
            "-T", linker, *objects, *libs,
            "-Wl,--gc-sections,--print-memory-usage", "-o", elf,
        ])
        stack = [line for path in temp.glob("*.su") for line in path.read_text().splitlines()]
    invoke([tools_dir / "arm-none-eabi-objcopy.exe", "-O", "binary", elf, binary])
    sizes = invoke([tools_dir / "arm-none-eabi-size.exe", elf])
    data = binary.read_bytes()
    sp, reset = struct.unpack_from("<II", data)
    if sp != 0x20020000 or reset & 1 == 0 or not 0x08000000 <= reset < 0x08000000 + len(data):
        raise RuntimeError("Firmware vector table did not match the F407 flash/RAM layout")
    return {
        "compiler": invoke([arm_gcc, "--version"]).splitlines()[0],
        "memory_usage": link.strip(), "section_sizes": sizes.strip(),
        "static_stack_frames": stack,
        "flash_address": "0x08000000", "initial_stack": hex(sp), "reset_vector": hex(reset),
        "binary_bytes": len(data), "binary_sha256": hashlib.sha256(data).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description="Verify both SNN kernels and build the F407 self-test.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("lab_firmware", type=Path)
    parser.add_argument("arm_gcc", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("work_dir", type=Path)
    parser.add_argument("--host-compiler", default="gcc")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--crossover", action="store_true", help="Build an exact-density sweep")
    mode.add_argument("--ann-tf-python", type=Path, help="Build a three-engine benchmark using this TF Python")
    parser.add_argument("--ai-root", type=Path, help="Folder containing the installed ST/AI Inc and Lib")
    parser.add_argument("--ann-density-sweep", action="store_true",
                        help="Compare low-density synthetic SNN inputs to the on-board ANN timing reference")
    args = parser.parse_args()
    if bool(args.ann_tf_python) != bool(args.ai_root):
        parser.error("--ann-tf-python and --ai-root must be passed together")
    if args.ann_density_sweep and not args.ann_tf_python:
        parser.error("--ann-density-sweep requires --ann-tf-python")
    weights_dir = SOURCE / "mnist_snn_int8"
    prior = json.loads((weights_dir / "metrics.json").read_text(encoding="utf-8"))
    if hashlib.sha256(args.dataset.read_bytes()).hexdigest() != prior["dataset_sha256"]:
        raise ValueError("MNIST differs from the INT8 SNN evaluation dataset")
    with np.load(weights_dir / "mnist_snn_int8.npz", allow_pickle=False) as archive:
        model = {key: archive[key].item() if archive[key].ndim == 0 else archive[key]
                 for key in archive.files}
    verify_bounds(model)
    if args.ann_tf_python:
        inputs, densities = rasters(args.dataset, model["steps"])
        ann_count = 3 if args.ann_density_sweep else 16
        names = [f"mnist-{i:02}" for i in range(ann_count)]
        if args.ann_density_sweep:
            sweep, sweep_names = ann_reference_cases(model["steps"], inputs.shape[2])
            inputs = np.concatenate((inputs[:, :ann_count], sweep), axis=1)
            names += sweep_names
            parity = {"mnist": ann_count, "synthetic": len(sweep_names)}
        else:
            indices = list(range(ann_count)) + [256 + i * 4 for i in range(6)] + [inputs.shape[1] - 4]
            names += [f"bernoulli-{density:.1%}" for density in densities[:6]] + ["all-zero"]
            inputs = inputs[:, indices]
            parity = {"mnist": ann_count, "synthetic": 6, "boundary": 1}
        indices = list(range(len(names)))
    elif args.crossover:
        inputs, names = crossover_cases(model["steps"], model["hidden_weight"].shape[1])
        indices = list(range(len(names)))
        parity = {"synthetic": len(names)}
    else:
        inputs, densities = rasters(args.dataset, model["steps"])
        indices, names = selftest_cases(inputs, densities)
        parity = {"mnist": 256, "synthetic": 36, "boundary": 4}
    expected = infer_integer(inputs, model)
    verify_c(args.host_compiler, weights_dir, args.work_dir.resolve(), inputs, expected,
             engines=("mnist_snn_int8_infer", "mnist_snn_int8_sparse"))
    print(f"Both host C kernels matched Python on all {inputs.shape[1]} rasters.", flush=True)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    vectors = golden_header(output / "snn_golden.h", inputs, expected, indices, names)
    if args.ann_tf_python:
        selected = np.random.default_rng(623)
        with np.load(args.dataset, allow_pickle=False) as data:
            selected_indices = selected.choice(len(data["x_test"]), 256, replace=False)[:ann_count]
            images = data["x_test"][selected_indices].reshape(-1, 784)
            labels = data["y_test"][selected_indices]
        ann_model = SOURCE / "mnist_ann_int8" / "mnist_ann_int8.tflite"
        with TemporaryDirectory(dir=args.work_dir.resolve()) as temp:
            pixels = Path(temp) / "pixels.npy"
            np.save(pixels, images, allow_pickle=False)
            command = [args.ann_tf_python, SOURCE / "generate_ann_board_vectors.py",
                       ann_model, pixels, output / "ann_golden.h"]
            scores = json.loads(invoke(command).splitlines()[-1])
        for i, logits in enumerate(scores):
            digest = 2166136261
            for byte in np.asarray(logits, dtype=np.int8).tobytes():
                digest = ((digest ^ byte) * 16777619) & 0xffffffff
            vectors[i].update(ann_hash=digest, mnist_test_index=int(selected_indices[i]),
                              label=int(labels[i]), ann_prediction=int(np.argmax(logits)),
                              snn_prediction=int(np.argmax(expected[0][i])))
    build = cross_build(args.arm_gcc, args.lab_firmware.resolve(), output, args.work_dir.resolve(),
                        alternate=args.crossover or bool(args.ann_tf_python), ai_root=args.ai_root)
    report = {
        "target": "STM32F407VGT6",
        "host_parity": {**parity,
                        "fields": ["logits", "all hidden spikes", "final membranes"]},
        "firmware_selftest": {"serial": "USART1 PA9 TX / PA10 RX, 115200 8N1",
                              "repeat_command": "R", "cases": vectors},
        "cross_build": build,
    }
    if args.crossover:
        report["crossover"] = {
            "bits_per_raster": inputs.shape[0] * inputs.shape[2],
            "seed": 20261124,
            "order": "First engine alternates by case and on each repeated sweep",
        }
    if args.ann_tf_python:
        report["ann"] = {
            "tflite_sha256": hashlib.sha256(ann_model.read_bytes()).hexdigest(),
            "models": "ANN on the original image; both SNNs on the same fixed raster derived from it",
            "timing": "DWT around inference, excluding input copy, encoding and output checks",
        }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(build["section_sizes"], flush=True)


if __name__ == "__main__":
    main()
