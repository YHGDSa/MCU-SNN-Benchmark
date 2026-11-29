# A5 K0–K5 微内核结果（ESP32-S3，2026-11-26）

- 状态：**PARTIAL_ESP32_MICROKERNEL_MEASURED_MODEL_INADEQUATE_STM32_BLOCKED**；门禁：**PENDING_CALIBRATION**
- STM32：`BLOCKED_HARDWARE_REMOVED_BY_USER`，未枚举/未烧录/未测量。

| 数据集 | K0 | K1 C s=0 | K4 B | K5 A | 选用 C 模型 | max rel | LOO | 充分? |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |
| mnist | 16 | 221,014 | 42,955,281 | 2,236,595 | cells+nonzero+hidden | 163.35% | 254.30% | NO |
| shd | 16 | 134,198 | 19,277,904 | 1,038,570 | cells+nonzero | 457.77% | 558.25% | NO |
| nmnist | 16 | 199,958 | 63,386,600 | 3,342,798 | cells+nonzero | 2653.16% | 3168.27% | NO |

## 布局效应

- mnist: K2 同 cell 数布局最大/最小比值 **10.91×**（level 0，3,576,970.5–39,013,220.5 cycles）。
- shd: K2 同 cell 数布局最大/最小比值 **9.56×**（level 0，1,539,727.5–14,722,920.5 cycles）。
- nmnist: K2 同 cell 数布局最大/最小比值 **12.47×**（level 0，4,540,352.5–56,614,159.0 cycles）。

## B / ANN 拟合

- 稠密 B：a=17.159，b=-222.541（R=0）。
- ANN：aA=22.447，cA=-11153.1（UNIDENTIFIABLE_NEGATIVE_WITHIN_RESIDUAL）。

## 限制

- ESP32 C cost is strongly layout-dependent: at the same cell count, random-spread and contiguous layouts differ by 9.6-12.5x.
- The V2 linear C(s) model alone is inadequate when layouts are deliberately varied; c1 is only meaningful conditional on a fixed layout/byte distribution.
- The chosen richer model may still have >20% max/LOO error; constants are reported with model inadequacy, not as closed calibration.
- STM32 is AVAILABLE; its microkernel comparison is reported separately. No closed c1 calibration or A5 pass is claimed.
- ESP32 timing does not disable interrupts and uses rsr.ccount.

