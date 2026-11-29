# A2 交错 A/B/C 报告（ESP32 新测 + STM32 冻结日志）

- 当前状态：board pairing **PASS**、输出等价 **PASS**；**A2 计时 CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN**（SHD）。
- 历史状态：**A2_full = PASS / SUPERVISOR_APPROVED**（2026-11-26 批准，保留不改）；2026-11-27 缓存审计后由修订文件降级。
- ESP32：单固件内 A/B/C 同跑，6 轮，6 种顺序排列，16/20/20 样本，输出 hash 全匹配。
- STM32：冻结日志每 trial 同跑 A/B/C，6 轮；ANN 固定最后，B/C 起始交替。

## 双平台配对统计

| 平台 | 数据集 | A/B | A/C | C/B | C 快于 A |
| --- | --- | ---: | ---: | ---: | ---: |
| ESP32 | mnist | 0.0518 | 0.0773 | 0.6706 | 0/16 |
| ESP32 | shd | 0.0539 | 0.1792 | 0.3026 | 0/20 |
| ESP32 | nmnist | 0.0523 | 0.1291 | 0.4047 | 0/20 |
| STM32 | mnist | 0.0111 | 0.0802 | 0.1389 | 0/16 |
| STM32 | shd | 0.0117 | 0.0758 | 0.1549 | 0/20 |
| STM32 | nmnist | 0.0110 | 0.1908 | 0.0578 | 0/20 |

## 检查

- esp32_three_datasets: PASS
- esp32_all_outputs_match: PASS
- esp32_six_order_permutations: PASS
- stm32_three_datasets: PASS
- stm32_phase1_logs_pass: PASS
- phase1_numeric_parity_pass: PASS
- sample_counts_16_20_20: PASS

## 限制

- ESP32 A/B/C were measured in a single combined firmware with six order permutations and six rounds.
- STM32 A/B/C are frozen 2026-11-25 logs: each trial runs all three engines, six trials per sample, but ANN is always last and only dense/sparse alternate the first position.
- ESP32 and STM32 ANN runtimes differ (portable INT8 C versus X-CUBE-AI/CMSIS-NN); cross-platform timing is not a hardware-only comparison.
- ANN timing covers ann_infer only; B/C includes the full T x N scan and trace writes.
- The STM32 evidence was audited in Phase 1 but not re-measured in this run.


## 2026-11-27 状态修订

- 输出等价性与全部 PASS 行不变。
- SHD B 紧跟 C 的中位数为 18,620,720 cycles，紧跟 A 为 19,311,958，差 -691,238（-3.58%）；SHD 单样本 B/C 轮间极差最高 6.03%/6.66%。
- A2 状态改为 **CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN**；MNIST/N-MNIST 计时稳定。
- 证据：`A2_CACHE_HYGIENE_AUDIT.json` / `.md`；历史审批 `A2_SUPERVISOR_APPROVAL.json` 保留不改。
