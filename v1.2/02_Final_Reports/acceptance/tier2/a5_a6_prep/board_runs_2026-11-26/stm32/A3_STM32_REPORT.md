# A3 STM32 与双平台报告（2026-11-26）

- STM32：**COMPLETE_WITH_REPORTED_UNRESOLVED**；STM32 状态：**AVAILABLE**
- 双平台：**EVIDENCE_COMPLETE_REVIEW_PENDING**（READY_FOR_SUPERVISOR_REVIEW）

| 平台 | 数据集 | 状态 | 密度括号 | 布局包络 |
| --- | --- | --- | --- | --- |
| STM32 | mnist | STABLE_BRACKET | 99.9–100.0% | 99.9–100.0% (0.1pp) |
| STM32 | shd | NO_CROSSING_IN_0_100_UNRESOLVED | 无交叉 | 无 |
| STM32 | nmnist | STABLE_BRACKET | 91.0–91.5% | 91.0–91.5% (0.5pp) |
| ESP32 | mnist | STABLE | 97.0–97.5% | 97.0–97.5% (0.5pp) |
| ESP32 | shd | STABLE | 95.0–95.5% | 95.0–96.0% (1.0pp) |
| ESP32 | nmnist | UNRESOLVED_LAYOUT_DEPENDENT | 97.0–97.5% | 90.0–99.0% (9.0pp) |

## 未分辨项

- ESP32 N-MNIST：布局级 90–95/98–99/97–97.5%，无共同 ≤1pp 包络。
- STM32 SHD：C/B 在 0–100% 全程 <1，无交叉点。

## 限制

- MNIST closes at 99.9-100% (0.1pp).
- SHD C/B stays below 1 through 100%; no crossing exists in the measured 0-100% range, reported unresolved.
- N-MNIST closes at 91.0-91.5% (0.5pp) after a data-driven fine scan; the requested 95.5-97% scan was also measured but is above the crossing.
- All 54 shared STM32 full/fine rasters (including 95.5-97%) are byte-identical to ESP32; the extra N-MNIST 90.5-94.5% points have no ESP32 counterpart.
- 双平台证据已齐，但正式 A3 总门禁需 supervisor 复核；本轮不宣称总门禁 PASS。

