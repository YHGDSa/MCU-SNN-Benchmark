# A5 布局感知模型（ESP32，layout-aware-0.1.0）

- 状态：**NEGATIVE_HOLDOUT_NOT_STABLE**；最佳模型：`layout_gbr_log`
- 记录数：102（K1 3、K2 90、K3 9）
- 新模型版本，不改变 A5 门禁；STM32 `BLOCKED_HARDWARE_REMOVED_BY_USER`。

| 模型 | 样本内 max/med | LOO max/med | 布局留出 max | 密度留出 max | K3 外部 max |
| --- | --- | --- | ---: | ---: | ---: |
| v2_c1_cells | 6834.1% / 34.1% | 6329.6% / 34.8% | 619.9% | 641.7% | 155.3% |
| layout_linear | 6704.6% / 17.5% | 9409.0% / 14.3% | 917.9% | 592.5% | 54.7% |
| layout_ridge | 4153.8% / 19.8% | 6194.8% / 20.1% | 504.2% | 324.0% | 55.5% |
| layout_gbr_log | 3.8% / 0.3% | 145.3% / 1.2% | 290.8% | 153.4% | 77.2% |

## 系数 / 重要度

- **v2_c1_cells** 原始系数（cycles/单位）：{'cells': 200481.2}，intercept=8372162.0
- **layout_linear** 原始系数（cycles/单位）：{'cells': 131.6, 'nonzero': 3289.1, 'runs': 231264.0, 'span': -236651.5, 'lines': 10525567.9, 'hidden': 20033.9}，intercept=-11382509.7
- **layout_ridge** 原始系数（cycles/单位）：{'cells': 57512.2, 'nonzero': 2300.5, 'runs': 238581.2, 'span': 7458.7, 'lines': 2014620.3, 'hidden': 20835.5}，intercept=-7788962.4
- **layout_gbr_log** 特征重要度：{'cells': 0.234, 'nonzero': 0.163, 'runs': 0.014, 'span': 0.063, 'lines': 0.5, 'hidden': 0.027}

## 失败案例（最佳模型，前 5）

| 数据集 | 类型 | level | layout | actual | predicted | rel |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| nmnist | K2 | 0 | 2 | 4,878,826 | 19,067,769 | 290.8% |
| shd | K2 | 0 | 2 | 1,917,904 | 6,170,428 | 221.7% |
| nmnist | K2 | 1 | 2 | 15,326,382 | 39,042,770 | 154.7% |
| shd | K2 | 1 | 2 | 3,692,298 | 7,244,805 | 96.2% |
| mnist | K3 | -2 | -3 | 28,659,709 | 6,531,023 | 77.2% |

- 最佳模型 `layout_gbr_log` 样本内残差 std = 209,300 cycles。

## 稳定性判定

- in_sample_max: 0.03804480401355635
- loo_max: 1.4534905862526477
- layout_holdout_max: 2.9082695115520223
- level_holdout_max: 1.5340444365817094
- k3_external_max: 0.7721182919037368
- threshold: 0.2
- stable: **False**

## 约束

- New model version only; V2 c1 is not claimed calibrated.
- A5 remains PENDING_CALIBRATION; no frozen data changed.
- STM32 remains BLOCKED_HARDWARE_REMOVED_BY_USER.

