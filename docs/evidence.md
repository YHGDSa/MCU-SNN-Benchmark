# Evidence scope

The published figures, logs, CSVs, and reports are selected from the 2026-11-26 course-project presentation bundle. The selection contains experiment records and omits machine-specific manifests, board images, toolchain paths, and raw dataset archives.

| Result | Source | Scope |
| --- | --- | --- |
| A2 interleaved timing and SNN output parity | [Serial logs and report](../data/a2/) | ESP32-S3, 240 MHz, 56 samples and six orders. Archived STM32 timing is available in the original summary report. The STM32 order schedule and ANN runtime differ from ESP32. |
| A3 density and crossover | [CSV files and reports](../data/a3/) | ESP32-S3 synthetic occupancy and layout grid. N-MNIST remains layout-dependent in the fine scan. |
| A4 time-step sweep | [CSV files and report](../data/a4/) | ESP32-S3 board traces for four time steps. Dataset accuracy numbers in the source report are from a separate desktop run. |
| A5 layout cost | [CSV and reports](../data/a5/) | ESP32-S3 synthetic K2 measurements. Model calibration remains open. |

Replay checks are based on recorded measurements. The output-hash check compares B and C for each ESP32-S3 A2 sample across six rounds. It does not recalculate model outputs from the original inputs and weights. The public snapshot cannot rebuild firmware or repeat board measurements.

![K2 layout effects at matched input cell counts](../charts/05_a5_layout.png)
