# ESP32-S3 MNIST ANN 首次上板记录（2026-11-26）

- 授权：用户确认“进行接下来的任务”，覆盖工具链安装、只读认板、Flash 备份、烧录与串口校验。
- 板端身份（2026-11-26 复核）：ESP32-S3 QFN56 rev v0.2，MAC `<board-mac>`，16 MB Flash，8 MB PSRAM，CH343 `VID_1A86&PID_55D3` 于 COM8。
- 与 `esp32/esp32_snn/probe.log` 的 MAC、Flash 容量、芯片型号一致。
- 现有 Flash 备份：`flash_backup/flash_full_16MB.bin`，16,777,216 B，SHA-256 `7acbe320d416b645a62e0ef2392bb8ee14a3fedf999a852bd7f71d30ae179222`。
- 构建：复制冻结 ANN 源到 `build/mnist_ann/`，仅补 `board_upload.flash_size = 16MB`；冻结源未改。
- 烧录分段：bootloader `0x0000`、partitions `0x8000`、boot_app0 `0xE000`、应用 `0x10000`。
- 串口：COM8，115200 8N1；固件上电自动运行 106 条 MNIST ANN 向量并打印 PASS/FAIL、cycles、hash。
- 边界：单次 q31 product rounding、A2 350 例范围、SHD 1507/T8 delegate limitation 不变；未改任何冻结 manifest。

## 结果

| 数据集 | 向量 | Flash B | RAM B | 烧录校验 | 六轮自检 | 周期中位数 min–max |
| --- | ---: | ---: | ---: | --- | --- | --- |
| mnist | 106 | 454,897 | 18,432 | PASS 4/4 | PASS 6 轮 | 2,222,042–2,280,536 |
| shd | 122 | 402,697 | 18,432 | PASS 4/4 | PASS 6 轮 | 1,011,435–1,039,805 |
| nmnist | 122 | 701,121 | 18,432 | PASS 4/4 | PASS 6 轮 | 3,305,282–3,398,525 |

T=25 同板 A/B/C 配对（A 新测，B/C 既有日志，**未交错**）：

| 数据集 | 样本 | A/B | A/C | C/B | C 快于 A |
| --- | ---: | ---: | ---: | ---: | ---: |
| mnist | 16 | 0.0520 | 0.0760 | 0.6841 | 0/16 |
| shd | 20 | 0.0551 | 0.1857 | 0.2972 | 0/20 |
| nmnist | 20 | 0.0527 | 0.1302 | 0.4045 | 0/20 |

- 门禁：`A_ann_board_selftest=PASS_3_DATASETS_6_ROUNDS`；`A2_board_pairing=PASS`；`A2_full=PASS`；`SUPERVISOR_APPROVED`；A5/A6 不变。
- 当前板上运行的是 N-MNIST ANN 镜像；完整 16 MB 备份可用 `esptool write_flash 0x0 flash_backup/flash_full_16MB.bin` 恢复。
- 构建只在隔离副本修了两处：16 MB Flash 配置与 `extern "C"` 头文件保护；数值 C 代码未改。上游缺陷位于 `acceptance/tier2/export_esp32_ann.py` 的 `MODEL_H`/`VECTORS_H` 模板；未改上游以保持 A2 导出/校验哈希链。
- A2 交错：三数据集合并 A/B/C 固件、6 轮、6 种顺序，288/360/360 全 PASS；详见 `A2_INTERLEAVED_REPORT.md`。
- A3 控制点：ESP32 0.975/0.980 ×3 布局×6 轮，C/B 0.999910→1.000452，括号跨 1；STM32 硬件被用户移除。
- A5 K0–K5：ESP32 三数据集完成；线性 C 模型受布局影响不充分，A5 PENDING。
- A3 全网格+细扫：ESP32 三数据集完成；MNIST/SHD 形成 ≤1pp 括号，N-MNIST 布局依赖未分辨（合法终态）。
- A4 variable-T：ESP32 三数据集 T=4/8/16/25 完成；STM32 A4 待做。
- STM32：AVAILABLE；A3 完成（MNIST 99.9–100%、N-MNIST 91.0–91.5%；SHD 无交叉未分辨）。
- A6：ESP32 9/9 独立镜像（A 上板，B/C 资源）；STM32 9 个硬件移除阻塞。
- A6 贡献：三个独立 ESP32 ANN A 镜像，独立进度 **3/18**；B/C 与 STM32 仍待建。
- 汇总：`BOARD_REPORT.md`、`board_ann_summary.json`、`abc_pairing.md`；证据哈希：`board_manifest.json`。

## 复现

```bash
python -m platformio run -d acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/build/mnist_ann
python -u acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/flash_ann.py
python -u acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/serial_capture.py \
  --manifest acceptance/tier2/esp32_ann/mnist/manifest.json \
  --log acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/selftest_serial.log \
  --out acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/selftest_result.json
```