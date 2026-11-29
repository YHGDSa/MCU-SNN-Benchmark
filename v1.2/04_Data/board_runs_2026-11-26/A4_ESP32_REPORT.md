# ESP32 A4 Variable-T 报告（2026-11-26）

- ESP32 variable-T：**COMPLETE**；A4 双平台：**CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN**
- A cycles 来源：A-only self-test 固件（非 A4 B/C 固件）；A/B、A/C 为跨固件 provisional，不作正式结论。
- B/C 同固件配对；MNIST/N-MNIST B/C 比值有效，SHD B/C 为 CONDITIONAL（轮间极差 5.58%/8.97%）。
- STM32 见 A4_DUAL_PLATFORM_REPORT。

## mnist

| T | s/r | A | B | C | A/B | A/C | C/B | 桌面 SNN/ANN | 板端校验 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 4 | 0.306–0.730 / 0.077–0.182 | 2,230,098 | 6,898,168 | 4,635,364 | 0.3233 | 0.4807 | 0.6720 | 100.00% / 100.00% | 96/96 |
| 8 | 0.615–1.454 / 0.077–0.182 | 2,236,236 | 13,773,717 | 9,250,440 | 0.1624 | 0.2417 | 0.6717 | 100.00% / 100.00% | 96/96 |
| 16 | 1.240–2.898 / 0.077–0.181 | 2,231,774 | 27,523,922 | 18,460,001 | 0.0811 | 0.1210 | 0.6707 | 100.00% / 100.00% | 96/96 |
| 25 | 1.960–4.519 / 0.078–0.181 | 2,236,844 | 42,994,280 | 28,842,334 | 0.0520 | 0.0776 | 0.6708 | 100.00% / 100.00% | 96/96 |

- 注：A 列来自 `*_selftest_6rounds.json` 的 A-only 固件六轮中位数；A/B、A/C 为跨固件 provisional。

## shd

| T | s/r | A | B | C | A/B | A/C | C/B | 桌面 SNN/ANN | 板端校验 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 4 | 0.533–2.543 / 0.133–0.636 | 1,026,964 | 2,981,759 | 2,305,932 | 0.3446 | 0.4470 | 0.7703 | 24.12% / 19.92% | 120/120 |
| 8 | 1.517–4.190 / 0.190–0.524 | 1,030,469 | 5,994,922 | 4,229,994 | 0.1715 | 0.2438 | 0.7046 | 38.78% / 25.71% | 120/120 |
| 16 | 1.636–5.081 / 0.102–0.318 | 1,032,802 | 11,945,062 | 5,626,872 | 0.0864 | 0.1833 | 0.4712 | 53.80% / 51.77% | 120/120 |
| 25 | 1.636–5.081 / 0.065–0.203 | 1,031,477 | 18,664,031 | 5,614,679 | 0.0552 | 0.1840 | 0.3020 | 60.60% / 56.10% | 120/120 |

- 注：A 列来自 `*_selftest_6rounds.json` 的 A-only 固件六轮中位数；A/B、A/C 为跨固件 provisional。

## nmnist

| T | s/r | A | B | C | A/B | A/C | C/B | 桌面 SNN/ANN | 板端校验 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 4 | 0.041–0.357 / 0.010–0.089 | 3,334,480 | 10,144,108 | 4,484,162 | 0.3287 | 0.7429 | 0.4419 | 52.70% / 34.59% | 120/120 |
| 8 | 0.134–0.538 / 0.017–0.067 | 3,336,243 | 20,283,899 | 8,683,224 | 0.1645 | 0.3843 | 0.4281 | 75.32% / 44.76% | 120/120 |
| 16 | 0.327–1.061 / 0.020–0.066 | 3,335,765 | 40,550,836 | 17,853,275 | 0.0823 | 0.1866 | 0.4403 | 90.59% / 73.42% | 120/120 |
| 25 | 0.527–1.436 / 0.021–0.057 | 3,338,212 | 63,354,789 | 25,651,178 | 0.0527 | 0.1301 | 0.4049 | 95.80% / 95.23% | 120/120 |

- 注：A 列来自 `*_selftest_6rounds.json` 的 A-only 固件六轮中位数；A/B、A/C 为跨固件 provisional。

## B/C C_over_B 95% CI（样本级配对 Bootstrap）

| 数据集 | T=4 | T=8 | T=16 | T=25 |
| --- | --- | --- | --- | --- |
| mnist | [0.6695, 0.6769] | [0.6681, 0.6802] | [0.6667, 0.6796] | [0.6672, 0.6776] |
| shd | [0.6848, 0.8105] | [0.6679, 0.7515] | [0.4181, 0.5334] | [0.2702, 0.3440] |
| nmnist | [0.4163, 0.4644] | [0.4145, 0.4531] | [0.4223, 0.4640] | [0.3975, 0.4222] |

## 检查

- three_datasets: PASS
- four_T_values_each: PASS
- sample_counts_16_20_20: PASS
- six_rounds_and_order: PASS
- bc_hashes_equal_and_expected: PASS
- board_expected_all_pass: PASS
- desktop_full_accuracy_present: PASS
- a_source_declared: PASS

## 限制

- B/C timing uses the runtime-steps kernel and is same-firmware; MNIST/N-MNIST B/C ratios are valid.
- A cycles are merged from the A-only self-test firmware, not the A4 B/C firmware; A/B and A/C are cross-firmware provisional and are not formal conclusions.
- MNIST desktop accuracy is the selected 16 frozen samples (auxiliary); full official-test A4 accuracy is SHD/N-MNIST.
- T=4/8/16/25 are prefix truncations of the frozen T=25 model, not retrained models.
- SHD B/C timing is CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN: round range reaches 5.58% (B) / 8.97% (C) at T=4, and BC/CB order differences exceed 1%; see A4_A3_CACHE_HYGIENE_AUDIT.
- The SHD high-T C plateau is a measured cycle plateau, coincident with trailing zero input steps; it is not an algorithmic saturation claim.
- STM32 A4 was completed separately; see stm32/A4_DUAL_PLATFORM_REPORT.json.
- ANN timing covers ann_infer only; B/C includes the full T x N scan.

