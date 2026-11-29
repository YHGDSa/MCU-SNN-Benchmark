# A5 K0–K5 微内核结果（STM32F407，2026-11-26）

- 状态：**PARTIAL_STM32_MICROKERNEL_MEASURED_MODEL_INADEQUATE**；门禁：**PENDING_CALIBRATION**
- STM32：AVAILABLE；K5 A 复用冻结 A2 ANN 中位数。

| 数据集 | K0 | K1 C s=0 | K4 B | K5 A | 选用 C 模型 | max rel | LOO | 充分? |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |
| mnist | 28 | 194,926 | 26,281,519 | 292,810 | cells+nonzero+hidden | 25.37% | 39.49% | NO |
| shd | 19 | 113,875 | 11,849,599 | 139,152 | cells+nonzero | 21.35% | 26.04% | NO |
| nmnist | 26 | 168,716 | 38,884,767 | 428,849 | cells+nonzero | 45.26% | 54.05% | NO |

## 布局效应

- mnist: K2 同 cell 数布局最大/最小比值 **1.20×**（level 0，2,829,660.0–3,406,513.0 cycles）。
- shd: K2 同 cell 数布局最大/最小比值 **1.20×**（level 0，1,296,157.0–1,556,159.5 cycles）。
- nmnist: K2 同 cell 数布局最大/最小比值 **1.18×**（level 0，4,431,441.0–5,245,214.0 cycles）。

## B / ANN 拟合

- 稠密 B：a=10.535，b=-157.131（R=0）。
- ANN：aA=2.824，cA=8026.2（POSITIVE_WITHIN_RESIDUAL）。

## 限制

- STM32 layout spread is 1.18-1.20x at the same cell count, much less than ESP32's 9.6-12.5x.
- The linear/covariate C model is still inadequate on STM32: max relative error 21-45%, LOO 26-54%, above the 20% target.
- STM32 is AVAILABLE; K5 A reuses frozen A2 ANN medians because the ANN model is T-independent.
- STM32 timing uses DWT CYCCNT at 168 MHz.
- No closed c1 calibration or A5 pass is claimed; both platforms remain PENDING_CALIBRATION.

