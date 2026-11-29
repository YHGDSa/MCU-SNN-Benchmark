# ESP32 A3 14 点全网格报告（2026-11-26）

- ESP32 14 点网格：**COMPLETE**；A3 细扫：**COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT**
- ESP32 A3 完整状态：**COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT**；双平台：**PENDING_A3_BOTH_PLATFORMS**
- STM32：`BLOCKED_HARDWARE_REMOVED_BY_USER`。

| 数据集 | 14 点/3 布局/6 轮 | 504 行 | 交叉括号 | 宽度 pp | ≤1pp |
| --- | --- | --- | --- | ---: | --- |
| mnist | 42 例 / 6 轮 | PASS | 95.0–97.5% | 2.5 | False |
| shd | 42 例 / 6 轮 | PASS | 95.0–97.5% | 2.5 | False |
| nmnist | 42 例 / 6 轮 | PASS | 95.0–97.5% | 2.5 | False |

## 检查

- esp32_three_datasets: PASS
- fourteen_densities_each: PASS
- three_layouts_six_rounds: PASS
- output_hashes_equal: PASS
- all_504_rows_pass: PASS
- stm32_control_measured: PENDING
- fine_scan_report_present: PASS

## 限制

- All three ESP32 datasets cross C/B=1 between 95% and 97.5%, a 2.5-percentage-point bracket.
- STM32 remains blocked by user hardware removal; no dual-platform or A5 claim is made.
- The 14-point grid closes only the ESP32 grid coverage, not the full A3 gate.
- The full-grid layouts are the fixed 3-mode set (random spread, contiguous, two-block); the earlier control-point firmware used a different random-spread layout set, so brackets are layout-set specific and not interchangeable.
- Fine scan is in A3_FINE_SCAN_REPORT.json: MNIST/SHD close with common <=1pp layout windows; N-MNIST is layout-dependent and remains unresolved.


## 2026-11-27 计时卫生补注

- 三数据集全网格低/中密度均存在 >1% 的 B/C 轮间极差（SHD B 7.91%、C 6.87%；MNIST C 4.11%；N-MNIST C 3.62%）。
- 因此全网格密度曲线标为 **CONDITIONAL_TIMING**，不作为正式结论。
- 高密度细扫稳定；95.0–96.0% 括号仍按“布局集敏感性”保留，见 `A4_A3_CACHE_HYGIENE_AUDIT.md`。
- 未上板、未重测。
