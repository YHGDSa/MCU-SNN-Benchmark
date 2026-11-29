# STM32 A3/A4 CSV 卫生审计（2026-11-27）

- 只读冻结 CSV；阈值 1%。

| 项 | mnist | shd | n-mnist |
| --- | ---: | ---: | ---: |
| A4 | 0.011% (STABLE) | 0.016% (STABLE) | 0.039% (STABLE) |
| A3 | 0.013% (STABLE) | 0.025% (STABLE) | 0.018% (STABLE) |

- STM32 无 D-Cache，A3/A4 轮间极差均 <0.05%，未发现 ESP32 式串扰；A4/A3 状态不变。
