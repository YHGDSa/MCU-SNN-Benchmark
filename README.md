[简体中文](README.zh-CN.md) · English

# MCU SNN Benchmark

**Input-zero-skipping SNN inference on resource-constrained microcontrollers**

An ongoing CIE6053 *AI Chips and Applications* course project. Developed independently to date by [YHGDSa](https://github.com/YHGDSa) with AI-agent assistance. This snapshot documents embedded inference and benchmarking on ESP32-S3 and STM32F407.

![A2 cycle ratios for new ESP32-S3 runs and archived STM32F407 runs](charts/02_a2_ratios.png)

## Measured results

The experiment compares three engines: **A** is an INT8 ANN, **B** is a dense temporal SNN, and **C** is an input-zero-skipping SNN. ESP32-S3 A2 runs all three engines in the same firmware, using six rounds and all six execution orders.

| Dataset | ESP32-S3 samples | Median sparse / dense cycles | Dense / sparse speedup¹ | Sparse faster than ANN |
| --- | ---: | ---: | ---: | ---: |
| MNIST | 16 | 0.6706 | **1.49×** | 0/16 |
| SHD | 20 | 0.3026 | **3.30×** | 0/20 |
| N-MNIST | 20 | 0.4047 | **2.47×** | 0/20 |

¹ Reciprocal of the median per-sample C/B ratio. Each sample's ratio uses its per-engine median over six rounds. These are kernel-scope cycle measurements. The ANN had the lowest measured cycles in these samples.

- **Density and time steps:** ESP32-S3 experiments covered 14 occupancy levels × 3 layouts and `T = 4, 8, 16, 25`. The fine scan left the N-MNIST crossover unresolved across layouts. [Density report](data/a3/A3_FINE_SCAN_REPORT.md) · [Time-step report](data/a4/A4_ESP32_REPORT.md)
- **Layout effect:** At the same occupied-cell count, the largest measured max/min cycle ratios for the K2 microkernel were **10.91×, 9.56×, and 12.47×** for MNIST, SHD, and N-MNIST. These synthetic layouts expose a limitation of occupancy-only prediction and motivate further calibration. [Microkernel report](data/a5/A5_MICROKERNEL_ESP32.md)

## Recompute from the published evidence

```bash
python scripts/recompute.py
```

Python 3.10+ and the standard library are sufficient. The script verifies the A2 sample counts, per-sample execution orders, and dense/sparse output hashes. It recomputes the speedups from serial logs and layout ratios from the A5 CSV. [Evidence scope](docs/evidence.md)

## Project status

Snapshot dated **2026-11-26**. ESP32-S3 A2 and the time-step sweep are complete. STM32F407 A2 uses archived board logs. The dual-platform A3/A4 runs, A5 cost calibration, and remaining STM32 resource measurements are in progress. The timing scope excludes end-to-end latency and energy.

This repository contains selected logs, CSVs, reports, figures, and a replay script for the recorded measurements. Firmware source, model weights, and the sample datasets are outside this snapshot.
