# A3 控制点 [0.975, 0.980] 报告（2026-11-26）

- 状态：**PARTIAL_ESP32_CONTROL_ALL_THREE_MEASURED_STM32_BLOCKED**；门禁：**PENDING_A3_BOTH_PLATFORMS**
- ESP32：三数据集 × 3 布局 × 6 轮，B/C 同光栅逐位一致。
- STM32：`BLOCKED_HARDWARE_REMOVED_BY_USER`，未枚举/未烧录/未测量。

| 数据集 | 0.975 C/B | 0.980 C/B | 跨 1? | 结论 |
| --- | ---: | ---: | --- | --- |
| mnist | 0.999910 | 1.000452 | True | 括号 [0.975,0.980] |
| shd | 1.002048 | 1.002392 | False | 窗口内未分辨，C 在两点均较慢 |
| nmnist | 1.002482 | 1.002765 | False | 窗口内未分辨，C 在两点均较慢 |

## 检查

- esp32_three_datasets: PASS
- esp32_six_rounds_three_layouts: PASS
- esp32_all_outputs_match: PASS
- esp32_order_alternates: PASS
- mnist_crossing_bracketed: PASS
- shd_nmnist_no_crossing_in_window: PASS
- stm32_control_measured: PENDING

## 限制

- ESP32 MNIST crosses C/B=1 inside [0.975,0.980]; SHD and N-MNIST do not (C is slower at both points), so their brackets are reported unresolved rather than fabricated.
- All ESP32 control points use 3 layouts x 6 rounds and B/C same-raster output equality.
- STM32 is blocked by user hardware removal; no STM32 enumeration, measurement, flash, or reset was performed.
- The full 14-point, three-layout, six-round grid remains incomplete on STM32.

