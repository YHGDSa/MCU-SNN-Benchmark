简体中文 · [English](README.md)

# 面向资源受限 MCU 的 SNN 稀疏推理优化与性能评测

原项目名 **「SNN 稀疏性红利断点」**。这是 CIE6053《AI Chips and Applications》课程项目终版，由 [YHGDSa](https://github.com/YHGDSa) 独立推进，使用 AI Agent 辅助开发与分析。在 ESP32-S3 和 STM32F407 上对比 INT8 ANN、稠密时序 SNN、输入跳零 SNN。

![A2 三种引擎的基线周期比](charts/02_a2_ratios.png)

## 终版结果

| 实验 | 结果 |
| --- | --- |
| A2 交错测试 | MNIST、SHD、N-MNIST 基线分别使用 16、20、20 个样本。跳零 SNN 相对稠密 SNN 内核加速 **1.49×、3.30×、2.47×**，所测样本中 ANN 最快。终版 SHD 重测通过输出等价核验，**C/B = 0.285651**，计时仍为条件性。 |
| A3 占用率与布局 | 覆盖 14 档占用率 × 3 种布局。N-MNIST 的性能交叉区间仍随布局变化。 |
| A4 时间步 | 终版 SHD 用同一固件测量三种引擎，覆盖 T = 4、8、16、25。输出等价通过，计时仍为条件性。 |
| A5 与 A6 | A5 成本模型标定仍待完善。A6 完成 **18/18** 套独立固件的资源盘点，统计口径包含测试向量。 |
| RQ5 | ESP32-S3 Flash/DRAM 为描述性结果。STM32 portable / X-CUBE-AI 周期比为 **3.280849**，权重导出不同，仅作运行库计时对比。 |

[终版板端验收报告](v1.2/04_Data/board_runs_2026-11-27/acceptance/NEW_BOARD_DATA_ACCEPTANCE_2026-11-27.md) · [状态口径对账](v1.2/STATUS_RECONCILIATION_2026-11-28.md)

## 源码与复算

```bash
python v1.2/04_Data/board_runs_2026-11-27/replay_public.py
python scripts/recompute.py
```

两个命令均只用 Python 标准库，无需接板。第一条从终版采集 CSV 复算 A2/A4 SHD 与 STM32 运行库的周期比，第二条复算 11 月 26 日基线。固件工程、数据和工具链依赖见 [v1.2 文件索引](v1.2/README.md)。实验计时覆盖规定的内核范围。
