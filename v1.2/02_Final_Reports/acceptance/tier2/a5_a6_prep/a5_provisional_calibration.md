# A5 临时标定（既有冻结日志事后拟合）

- 生成时间：2026-11-26T14:53:21.122131+00:00
- 状态：**PARTIAL_BOTH_PLATFORMS_MICROKERNEL_MEASURED_MODEL_INADEQUATE**；门禁：**PENDING_CALIBRATION**；版本：1.8.0（取代 1.7.0）
- 边界：这不是 V2 §4.4 要求的微内核标定；未新增测量；A5 未通过。
- V2 §5.2 冻结对照区间 [0.975, 0.980]：原有 7 条序列内实测点为 0；A3 增量已补 ESP32 6 点（0.975/0.98 × 3 布局 × 6 轮），STM32 仍为 0；合计计数 **18**，判废区间 12 点。
- 覆盖 V2 §5.2 对照区间的实测括号（可作结论）：esp32/mnist/full_range、esp32/mnist/a3_control；判废或不覆盖的括号（仅审计）：stm32/mnist/high_density。
- 修订依据：acceptance/tier2/a5_a6_prep/CORRECTIONS_2026-11-26.md; acceptance/tier2/a5_a6_prep/AUDIT_FINDINGS_2026-11-26.md（C-1/C-2/C-3）。

## 模型

`B = T*(a*M + b*H) + R`；`C = T*c0 + c1*N*s + R`；`A = aA*MA + cA`；`M = N*H + H*O`，`s = r*T`，T=25。

## 分段 C(s) 拟合与断点

| 平台 | 数据集 | 序列 | 点数 | r 范围 | 选用拟合 | c1 | c1/H | 选用 R² | 全段 R² | 全段最大误差 | 样本内误差 | LOO 误差 | <20%（内/外） | 模型 r* | 实测括号 | 断点状态 |
| --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| stm32 | mnist | low_density | 42 | 0.0018–0.1566 | all_points | 1,466.29 | 11.46 | 0.9990 | 0.9990 | 3.58% | 3.58% | 6.10% | PASS/PASS | 外推 0.9067（不作结论） | 未分辨 | NOT_RESOLVED_REQUIRES_A3_GRID |
| stm32 | mnist | high_density | 39 | 0.7500–1.0000 | high_density_segment | 1,288.99 | 10.07 | 1.0000 | 1.0000 | 0.00% | 0.00% | 0.00% | PASS/PASS | 0.9995（括号无效） | 0.999490–0.999541（D-05 判废） | NOT_RESOLVED_REQUIRES_A3_GRID |
| stm32 | shd | real | 20 | 0.0654–0.2033 | all_points | 676.38 | 10.57 | 0.9995 | 0.9995 | 1.03% | 0.60% | 0.69% | PASS/PASS | 外推 0.9863（不作结论） | 未分辨 | NOT_RESOLVED_REQUIRES_A3_GRID |
| stm32 | nmnist | real | 20 | 0.0211–0.0574 | all_points | 765.06 | 11.95 | 0.9982 | 0.9982 | 2.14% | 0.69% | 0.79% | PASS/PASS | 外推 0.8711（不作结论） | 未分辨 | NOT_RESOLVED_REQUIRES_A3_GRID |
| esp32 | mnist | full_range | 65 | 0.0000–1.0000 | high_density_segment | 169.49 | 1.32 | 0.9997 | 0.6742 | 10662.09% | 0.06% | 0.06% | PASS/PASS | 0.9700 | 0.950000–0.990000 | BRACKETED_BY_MEASUREMENTS |
| esp32 | shd | real | 20 | 0.0654–0.2033 | all_points | 1,359.63 | 21.24 | 0.8462 | 0.8462 | 11.73% | 7.25% | 9.07% | PASS/PASS | 外推 0.6915（不作结论） | 未分辨 | NOT_RESOLVED_REQUIRES_A3_GRID |
| esp32 | nmnist | real | 20 | 0.0211–0.0574 | all_points | 1,748.82 | 27.33 | 0.3885 | 0.3885 | 17.86% | 5.08% | 6.02% | PASS/PASS | 外推 0.4154（不作结论） | 未分辨 | NOT_RESOLVED_REQUIRES_A3_GRID |

样本内误差在参与拟合的点上计算，只表示分段线性形式与自身数据一致；LOO 误差为留一外推估计。只有两者都 <20% 且对照区间被实测覆盖或跨越时 `claim_allowed` 才为 true。

`c1` 单位为 cycles/(占用输入格·步)；`c1/H` 为每突触每步的边际成本，可与稠密 a 对照。不同密度段来自不同构建，未拼接。

ESP32 MNIST 的“全段 R²/全段最大误差”反映低密度非线性；断点与关键区间使用高密度段拟合，因此两者会同时出现，不能混读。

## 低密度非线性证据

- ESP32 MNIST 在 r=0.0000–0.0895 内，B 基本不变，而 C 从 227,408 跳到 37,182,578 cycles（163.5×）。
- 说明 C 主要由隐藏活动/状态更新触发，而非仅由输入占用格 s 决定；单一线性 c1 无法覆盖全区间。

## 稠密 B 拟合（跨数据集）

- **stm32** R=0 两参数：a=10.535 cycles/synapse/step，b=-156.829 cycles/hidden/step。
  - 三参数精确解（0 自由度）：a=10.548，b=-134.658，R=-85682.0 cycles。
  - mnist（low_density）：实测 26,282,751.5，R=0 预测 26,264,315.5（0.07%）。
  - shd（real）：实测 11,849,699.0，R=0 预测 11,884,867.8（0.30%）。
  - nmnist（real）：实测 38,885,305.5，R=0 预测 38,887,008.7（0.00%）。
- **esp32** R=0 两参数：a=17.194 cycles/synapse/step，b=-306.976 cycles/hidden/step。
  - 三参数精确解（0 自由度）：a=17.417，b=71.645，R=-1463266.4 cycles。
  - mnist（full_range）：实测 43,018,595.5，R=0 预测 42,703,747.4（0.73%）。
  - shd（real）：实测 18,715,515.8，R=0 预测 19,316,124.8（3.21%）。
  - nmnist（real）：实测 63,358,251.0，R=0 预测 63,387,338.1（0.05%）。

## ANN 拟合

- **stm32（既有日志）**：aA=2.824 cycles/synapse，cA=8037.1 cycles（1 自由度）。
  - mnist: 实测 292,850.0，预测 295,022.7 （0.74%）。
  - shd: 实测 139,152.0，预测 138,156.5 （0.72%）。
  - nmnist: 实测 428,849.5，预测 427,672.3 （0.27%）。
- **esp32（2026-11-26 板端六轮）**：OLS aA=22.474 cycles/synapse，cA=-17698.8 cycles；cA 状态 `UNIDENTIFIABLE_NEGATIVE_WITHIN_RESIDUAL`。
  - 单数据集斜率 22.009–22.463 cycles/synapse；OLS 最大相对残差 1.32%。
  - cA=0 约束斜率 22.323，最大相对残差 1.42%。
  - mnist: 实测六轮中位数 2,236,844.0，斜率 22.009，OLS 相对残差 1.32%。
  - shd: 实测六轮中位数 1,031,477.0，斜率 22.384，OLS 相对残差 1.31%。
  - nmnist: 实测六轮中位数 3,338,211.8，斜率 22.463，OLS 相对残差 0.48%。

## 跨平台边界（F-5）

- ESP32 ANN 斜率为 22.474 cycles/synapse，STM32 为 2.824；差异主要来自运行库实现（portable INT8 C 对 X-CUBE-AI/CMSIS-NN），不是纯硬件差异。
- ANN 只计 `ann_infer`；B/C 计完整 T×N 扫描与 trace 写入。A/B 比值不能写成纯架构结论。

## A3 控制点增量（ESP32 三数据集）

| 数据集 | 0.975 C/B | 0.980 C/B | 跨 1? | 结论 |
| --- | ---: | ---: | --- | --- |
| mnist | 0.999910 | 1.000452 | True | 括号 [0.975,0.98] |
| shd | 1.002048 | 1.002392 | False | 未分辨（C 两点均慢） |
| nmnist | 1.002482 | 1.002765 | False | 未分辨（C 两点均慢） |

- STM32 在 0.975/0.980 仍为 0 布局且硬件被用户移除；A3 双平台门禁仍 PENDING。

## A5 K0–K5 微内核（ESP32）

- 状态：`PARTIAL_ESP32_MICROKERNEL_MEASURED_MODEL_INADEQUATE_STM32_BLOCKED`；STM32：`BLOCKED_HARDWARE_REMOVED_BY_USER`。
| 数据集 | 选用模型 | max rel | LOO | 布局最大/最小 | 模型充分? |
| --- | --- | ---: | ---: | ---: | --- |
| mnist | cells+nonzero+hidden | 163.35% | 254.30% | 10.91× | NO |
| shd | cells+nonzero | 457.77% | 558.25% | 9.56× | NO |
| nmnist | cells+nonzero | 2653.16% | 3168.27% | 12.47× | NO |

- 结论：C 成本由布局/非零字节支配，V2 线性 c1 在布局变化下不可辨识；A5 保持 PENDING。

## A5 K0–K5 双平台对比

| 数据集 | ESP32 布局比 | STM32 布局比 | ESP32 max rel | STM32 max rel |
| --- | ---: | ---: | ---: | ---: |
| mnist | 10.91× | 1.20× | 163.4% | 25.4% |
| shd | 9.56× | 1.20× | 457.8% | 21.4% |
| nmnist | 12.47× | 1.18× | 2653.2% | 45.3% |

- STM32 的 C 成本对布局远不敏感（1.2×），但线性/协变量模型仍超过 20%；两平台均不能宣称 c1 标定。

## 布局感知模型（新版本，仅引用）

- `layout-aware-0.1.0` 状态：`NEGATIVE_HOLDOUT_NOT_STABLE`；最佳模型 `layout_gbr_log`。
- 样本内 max 3.8%，LOO max 145.3%，布局留出 max 290.8%，密度留出 max 153.4%，K3 外部 max 77.2%。
- 该模型不改变 A5 门禁；V2 `c1` 未被宣称标定，A5 仍 PENDING。

## 可辨识性与限制

- C(s) slope is identifiable within a series, but the slope differs by occupancy regime.
- c0 and R enter C only through the intercept T*c0+R and are not separately identifiable from C(s).
- Dense a and b are exactly determined only when R is fixed (R=0 fit has 1 residual degree of freedom); the 3-parameter fit has 0 degrees of freedom.
- ANN aA and cA use three dataset points, leaving 1 residual degree of freedom; the ESP32 ANN baseline exists but a negative cA is not identifiable as a physical constant.
- ESP32 low-density sparse cycles are not a function of s alone, so a single linear c1 cannot describe the full range.
- Microkernel measurements varying one factor at a time are still required by V2 section 4.4.

## 断点结论边界

- stm32/mnist/low_density：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.9067，实测 r≤0.1566，provenance=VALID_FROZEN_LOG）。
- stm32/mnist/high_density：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.9995，实测 r≤1.0000，provenance=SUPERSEDED_BY_PHASE1_D05）。
- stm32/shd/real：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.9863，实测 r≤0.2033，provenance=VALID_FROZEN_LOG）。
- stm32/nmnist/real：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.8711，实测 r≤0.0574，provenance=VALID_FROZEN_LOG）。
- esp32/mnist/full_range：BRACKETED_BY_MEASUREMENTS（r*=0.9700，实测 r≤1.0000，provenance=VALID_FROZEN_LOG，括号宽度 ±0.020（受该构建密度网格分辨率限制））。
- esp32/shd/real：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.6915，实测 r≤0.2033，provenance=VALID_FROZEN_LOG）。
- esp32/nmnist/real：NOT_RESOLVED_REQUIRES_A3_GRID（r*=0.4154，实测 r≤0.0574，provenance=VALID_FROZEN_LOG）。

A5 仍需微内核实测；本文件只证明拟合管线可用、给出分段临时常数，并记录现有整核数据不支持单一线性 c1。ESP32 A3 已在 [0.975,0.980] 内补测 6 点并夹住 C/B=1；STM32 仍需补测后才能形成双平台结论。

