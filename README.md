[简体中文](README.zh-CN.md) · **English**

# MCU SNN Benchmark

**Input-zero-skipping sparse SNN inference optimization and cycle-level benchmarking on resource-constrained MCUs (ESP32-S3 & STM32F407).**

This repository compares three INT8 inference kernels — **INT8 ANN**, **dense temporal SNN**, and **input-zero-skipping sparse SNN** — across MNIST, SHD, and N-MNIST directly on MCU hardware, analyzing when input sparsity translates into real cycle savings and where memory/spatial layout breaks occupancy-based cost models.

![On-board cycle ratio comparison across INT8 ANN, dense SNN, and sparse SNN](charts/02_a2_ratios.png)

## Key Findings

- **On-board sparse SNN speedup (ESP32-S3)**: Using 6 rounds × 6 interleaved execution orders across 56 board samples, input-zero-skipping SNN achieves **1.49×** (MNIST), **2.47×** (N-MNIST), and **3.30×** (SHD) kernel cycle speedup over dense SNN while maintaining bit-exact numerical equivalence against independent NumPy/C references (INT8 ANN remains fastest on these baselines).
- **Sparsity occupancy alone does not predict MCU latency**: Sweeping 14 input occupancy levels × 3 spatial layouts (`contiguous`, `two blocks`, `random spread`) and time steps `T = 4, 8, 16, 25` shows up to **9.6–12.5×** cycle variation at the exact same occupancy count, highlighting the dominant effect of memory locality and branch structure on MCU sparse kernels.
- **Cross-runtime & firmware footprint profiling**: Completed Flash/DRAM resource inventories across **18** standalone firmware images on ESP32-S3, plus portable C vs. X-CUBE-AI runtime cycle comparison (`3.28×` ratio) on STM32F407.

![Layout dependence of sparse SNN kernel cycles at identical input occupancy](charts/05_a5_layout.png)

## Benchmark Summary

| Benchmark Dimension | Setup & Key Result |
| --- | --- |
| Interleaved on-board speedups | 56 samples (16 MNIST / 20 SHD / 20 N-MNIST) on ESP32-S3: **1.49× / 3.30× / 2.47×** sparse vs. dense SNN speedup; SHD unified-firmware rerun confirms numerical equivalence with sparse/dense cycle ratio **0.286** |
| Occupancy × spatial layout sweep | 14 occupancy levels × 3 layouts; sparse/dense crossover depends strongly on spatial clustering rather than density alone |
| Time-step scaling | Unified SHD firmware evaluated across `T = 4, 8, 16, 25` with verified output equivalence |
| Firmware & runtime inventory | **18/18** standalone firmware Flash/DRAM profiles on ESP32-S3; STM32F407 portable C / X-CUBE-AI cycle ratio **3.28×** |

Detailed reports: [Board acceptance data report](v1.2/04_Data/board_runs_2026-11-27/acceptance/NEW_BOARD_DATA_ACCEPTANCE_2026-11-27.md) · [v1.2 source & data map](v1.2/README.md)

## Reproducing the Metrics (No Hardware Required)

Both replay scripts use only the Python standard library and recompute all published cycle ratios directly from the captured board CSV logs:

```bash
python v1.2/04_Data/board_runs_2026-11-27/replay_public.py
python scripts/recompute.py
```

To build ESP32-S3 firmware locally with PlatformIO:

```bash
python -m platformio run -d v1.2/05_Firmware/source/shd_a2_hygiene
```

## Scope & Notes

- Measurements reflect **kernel-level CPU cycle counts** on ESP32-S3 and STM32F407; end-to-end I/O latency and board power measurement are outside current scope.
- Firmware resource tables include embedded test vectors; STM32 portable C vs. X-CUBE-AI figures compare distinct runtime export pipelines. Analytical cost-model calibration remains future work.
- See [v1.2/README.md](v1.2/README.md) for firmware layout, toolchain requirements, and dataset licenses (MNIST, SHD, N-MNIST).
