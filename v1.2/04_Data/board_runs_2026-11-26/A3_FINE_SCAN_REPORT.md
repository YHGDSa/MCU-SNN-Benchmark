# ESP32 A3 0.5 点细扫报告（2026-11-26）

- ESP32 fine scan：**COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT**；ESP32 A3：**COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT**
- STM32：`BLOCKED_HARDWARE_REMOVED_BY_USER`；双平台仍 pending。

| 数据集 | 密度级括号 | 布局级括号 | 布局包络 | 稳定? |
| --- | --- | --- | --- | --- |
| mnist | 97.0–97.5% | L1:97.0–97.5; L2:97.0–97.5; L3:97.0–97.5 | 97.0–97.5% | True |
| shd | 95.0–95.5% | L1:95.5–96.0; L2:95.5–96.0; L3:95.0–95.5 | 95.0–96.0% | True |
| nmnist | 97.0–97.5% | L1:90.0–95.0; L2:98.0–99.0; L3:97.0–97.5 | 90.0–99.0% | False |

## 检查

- three_datasets_measured: PASS
- fine_scan_4_densities_12_cases_6_rounds: PASS
- fine_scan_outputs_equal: PASS
- mnist_stable: PASS
- shd_stable: PASS
- nmnist_layout_dependent_disclosed: PASS
- stm32_blocked: PASS

## 限制

- MNIST and SHD close with layout-bracket envelopes <=1pp; N-MNIST does not.
- N-MNIST layout 1 crosses between 90-95%, layout 2 between 98-99%, layout 3 between 97-97.5%; no common 1pp window exists.
- Fine scan uses the same three layout modes and production kernel as the full grid.
- STM32 remains BLOCKED_HARDWARE_REMOVED_BY_USER; the dual-platform A3 gate stays pending.


## 2026-11-27 计时卫生补注

- 细扫 B/C 轮间极差 <0.05%，计时稳定；括号保留。
- 括号仍是三模式布局集敏感性结果，不是冻结全随机协议复现。
