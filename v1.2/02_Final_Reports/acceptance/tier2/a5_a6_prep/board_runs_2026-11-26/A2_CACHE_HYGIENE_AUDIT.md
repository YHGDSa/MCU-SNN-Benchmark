# A2 缓存/顺序串扰审计（2026-11-27，离线）

- 结论：A2 输出等价性不受影响；计时状态 **CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN**。
- 只读重算冻结串口日志；未枚举、未烧录、未测量。

| 数据集 | 行数 | B 极差 | C 极差 | B(C-A) | C(B-A) | 判定 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| mnist | 288 | 0.012% | 0.041% | -1,380 (-0.003%) | +4,724 (+0.016%) | STABLE |
| shd | 360 | 6.029% | 6.659% | -691,238 (-3.579%) | +84,104 (+1.480%) | CACHE_CROSSTALK_SUSPECTED |
| nmnist | 360 | 0.030% | 0.153% | -7,158 (-0.011%) | -16,188 (-0.063%) | STABLE |

## Bootstrap 95% CI（样本级配对比值）

| 数据集 | C/B | A/B | A/C |
| --- | --- | --- | --- |
| mnist | 0.6706 [0.6669, 0.6864] | 0.0518 [0.0518, 0.0519] | 0.0773 [0.0755, 0.0777] |
| shd | 0.3026 [0.2675, 0.3410] | 0.0539 [0.0537, 0.0540] | 0.1792 [0.1573, 0.2023] |
| nmnist | 0.4047 [0.3974, 0.4230] | 0.0523 [0.0522, 0.0523] | 0.1291 [0.1238, 0.1314] |

## 结论

- The SHD split is consistent with shared-weight/instruction-cache carry-over from C into B, but causality is not proven without a warmup/flush ablation.
- MNIST/N-MNIST 的轮间极差与前后引擎差异均在阈值内；SHD 超出 1% 阈值。
- 重跑卫生要求：
  - Add one untimed warmup pass per engine before each timed block.
  - Either flush/invalidate the relevant cache between engines or time each engine in a separate boot/firmware block.
  - Keep six rounds and balanced order, and report the predecessor stratum and round range for every dataset.
  - Treat A2 SHD A/B and A/C ratios as conditional until the hygiene rerun is complete.

