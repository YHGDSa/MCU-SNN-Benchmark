[简体中文](README.zh-CN.md) · English

# MCU SNN Benchmark

**Input-zero-skipping SNN inference on resource-constrained MCUs**

Final public snapshot of the CIE6053 *AI Chips and Applications* course project, developed independently by [YHGDSa](https://github.com/YHGDSa) with AI-agent assistance. It compares INT8 ANN, dense temporal SNN, and input-zero-skipping SNN on ESP32-S3 and STM32F407.

![Baseline A2 cycle ratios for the three engines](charts/02_a2_ratios.png)

## Final results

| Experiment | Result |
| --- | --- |
| A2 interleaved benchmarks | The 16/20/20-sample baseline measured 1.49×, 3.30×, and 2.47× dense-to-sparse SNN speedups for MNIST, SHD, and N-MNIST. ANN remained fastest in these samples. The final SHD rerun passed output equivalence with **C/B = 0.285651** under conditional timing. |
| A3 density and layout | 14 occupancy levels × 3 layouts. The N-MNIST crossover remained layout-dependent. |
| A4 time steps | Final SHD rerun used the same firmware for A/B/C and tested T = 4, 8, 16, and 25. Output equivalence passed and timing remains conditional. |
| A5 and A6 | A5 cost-model calibration remains open. A6 completed **18/18** independent firmware resource inventories, including test vectors. |
| RQ5 | Flash/DRAM results on ESP32-S3 are descriptive. The STM32 portable / X-CUBE-AI ratio of **3.280849** compares runtime libraries with different model exports. |

[Final board acceptance report](v1.2/04_Data/board_runs_2026-11-27/acceptance/NEW_BOARD_DATA_ACCEPTANCE_2026-11-27.md) · [Status reconciliation](v1.2/STATUS_RECONCILIATION_2026-11-28.md)

## Source and reproducibility

```bash
python v1.2/04_Data/board_runs_2026-11-27/replay_public.py
python scripts/recompute.py
```

Both commands use the Python standard library. The first recomputes final A2/A4 SHD and STM32 runtime ratios from the capture CSVs. The second reproduces the 2026-11-26 baseline. Neither command needs hardware access.

See the [v1.2 file map](v1.2/README.md) for firmware source, data, toolchain dependencies, and the scope of the public snapshot. Cycle measurements cover the documented benchmark functions. End-to-end latency and energy were outside the measurement scope.
