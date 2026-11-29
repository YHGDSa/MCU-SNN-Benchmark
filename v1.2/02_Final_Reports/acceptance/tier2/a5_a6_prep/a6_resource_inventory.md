# A6 资源证据盘点（合并 + 独立）

- 生成时间：2026-11-27T13:33:10.657958+00:00
- 状态：**PASS (RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED; supervisor accepted 2026-11-27)**；门禁：**PASS**（18/18）；SUPERVISOR_APPROVED
- A6 口径：**RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED**；scope confirmation：**SUPERVISOR_ACCEPTED_2026-11-27**
- 独立镜像：**18/18**（ESP32 9/9；STM32 A/B/C 9/9）
- 板端访问：**NONE_FOR_THIS_INVENTORY**（本 inventory 只读；项目板端动作见 `AUTHORIZED_FLASH_AND_SERIAL_IN_2026-11-26_BOARD_RUN`）
- 结论边界：合并镜像只报总量；符号级分解仅作诊断，不替代独立镜像门禁。

## 镜像总量（合并 + 3 个独立 ESP32 ANN A）

| 镜像 | 平台/数据集 | 引擎 | ELF Flash | ELF RAM | 构建日志 Flash | 构建日志 RAM | bin |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| stm32_mnist_three_engine | STM32F407VGT6/mnist | A+B+C | 288,652 | 12,200 | n/a | n/a | 288,688 |
| stm32_mnist_bc_selftest | STM32F407VGT6/mnist | B+C | 144,400 | 8,392 | n/a | n/a | 144,408 |
| stm32_mnist_bc_crossover | STM32F407VGT6/mnist | B+C | 201,640 | 8,392 | n/a | n/a | 201,648 |
| stm32_mnist_ann_density_sweep | STM32F407VGT6/mnist | A+B+C | 325,560 | 12,200 | n/a | n/a | 325,584 |
| stm32_shd_benchmark | STM32F407VGT6/shd | A+B+C | 166,300 | 14,168 | n/a | n/a | 166,328 |
| stm32_nmnist_benchmark | STM32F407VGT6/nmnist | A+B+C | 503,872 | 18,960 | n/a | n/a | 503,888 |
| esp32_mnist_bc_main | ESP32-S3/mnist | B+C | 529,673 | 76,803 | 529,417 | 22,184 | 529,776 |
| esp32_mnist_bc_refinement | ESP32-S3/mnist | B+C | 450,537 | 76,803 | 450,281 | 22,184 | 450,640 |
| esp32_shd_bc | ESP32-S3/shd | B+C | 357,245 | 74,987 | 356,989 | 20,368 | 357,360 |
| esp32_nmnist_bc | ESP32-S3/nmnist | B+C | 560,337 | 74,947 | 560,081 | 20,328 | 560,448 |
| esp32_ann_mnist_independent_a | ESP32-S3/mnist | A | 455,153 | 73,051 | 454,897 | 18,432 | 455,264 |
| esp32_ann_shd_independent_a | ESP32-S3/shd | A | 402,953 | 73,051 | 402,697 | 18,432 | 403,056 |
| esp32_ann_nmnist_independent_a | ESP32-S3/nmnist | A | 701,377 | 73,051 | 701,121 | 18,432 | 701,488 |
| esp32_mnist_b_independent | ESP32-S3/mnist | B | 527,033 | 76,803 | 526,777 | 22,184 | 527,136 |
| esp32_mnist_c_independent | ESP32-S3/mnist | C | 527,001 | 76,803 | 526,745 | 22,184 | 527,104 |
| esp32_shd_b_independent | ESP32-S3/shd | B | 356,009 | 74,987 | 355,753 | 20,368 | 356,112 |
| esp32_shd_c_independent | ESP32-S3/shd | C | 355,985 | 74,987 | 355,729 | 20,368 | 356,096 |
| esp32_nmnist_b_independent | ESP32-S3/nmnist | B | 559,017 | 74,947 | 558,761 | 20,328 | 559,120 |
| esp32_nmnist_c_independent | ESP32-S3/nmnist | C | 558,973 | 74,947 | 558,717 | 20,328 | 559,088 |
| stm32_mnist_b_independent | STM32F407VGT6/mnist | B | 159,836 | 8,392 | n/a | n/a | 159,848 |
| stm32_mnist_c_independent | STM32F407VGT6/mnist | C | 159,860 | 8,392 | n/a | n/a | 159,872 |
| stm32_shd_b_independent | STM32F407VGT6/shd | B | 91,688 | 6,576 | n/a | n/a | 91,696 |
| stm32_shd_c_independent | STM32F407VGT6/shd | C | 91,748 | 6,576 | n/a | n/a | 91,760 |
| stm32_nmnist_b_independent | STM32F407VGT6/nmnist | B | 294,696 | 6,536 | n/a | n/a | 294,704 |
| stm32_nmnist_c_independent | STM32F407VGT6/nmnist | C | 294,708 | 6,536 | n/a | n/a | 294,720 |
| stm32_mnist_a_independent | STM32F407VGT6/mnist | A | 126,920 | 8,448 | n/a | n/a | 126,928 |
| stm32_shd_a_independent | STM32F407VGT6/shd | A | 72,844 | 8,136 | n/a | n/a | 72,856 |
| stm32_nmnist_a_independent | STM32F407VGT6/nmnist | A | 207,364 | 12,968 | n/a | n/a | 207,376 |

说明：ESP32 构建日志的 RAM 与 ELF 的 `esp32_dram` 分项逐镜像一致；ELF RAM 另含 IRAM 54,603 B 与 RTC 16 B，不可与构建日志 RAM 互换。ESP32 链接器生成的 `*dummy` 预留段已排除。STM32 报告另有 8,192 B 栈预留，未计入 ELF 段。

## 符号级组成（诊断，非门禁）

| 镜像 | 代码 | 其中内核 | 运行时表 | 权重 | 测试向量 | 状态缓冲 | 其他数据 | 数据覆盖率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| stm32_mnist_three_engine | 12,732 | 8,194 | 392 | 204,592 | 69,078 | 6,632 | 991 | 0.982 |
| stm32_mnist_bc_selftest | 2,120 | 1,436 | 392 | 102,184 | 39,328 | 3,712 | 65 | 0.967 |
| stm32_mnist_bc_crossover | 2,216 | 1,532 | 392 | 102,184 | 95,862 | 3,712 | 66 | 0.973 |
| stm32_mnist_ann_density_sweep | 12,744 | 8,206 | 392 | 204,592 | 105,588 | 6,502 | 991 | 0.982 |
| stm32_shd_benchmark | 12,740 | 8,206 | 392 | 93,056 | 58,160 | 4,700 | 1,031 | 0.945 |
| stm32_nmnist_benchmark | 12,720 | 8,186 | 392 | 298,032 | 190,900 | 9,336 | 991 | 0.982 |
| esp32_mnist_bc_main | 199,990 | 965 | 1,027 | 102,236 | 159,794 | 3,873 | 25,250 | 0.862 |
| esp32_mnist_bc_refinement | 199,990 | 965 | 1,027 | 102,236 | 81,138 | 3,873 | 25,250 | 0.822 |
| esp32_shd_bc | 199,994 | 980 | 1,027 | 46,468 | 44,184 | 2,017 | 25,290 | 0.722 |
| esp32_nmnist_bc | 200,014 | 966 | 1,027 | 148,956 | 144,684 | 2,017 | 25,250 | 0.876 |
| esp32_ann_mnist_independent_a | 199,494 | 794 | 1,027 | 102,236 | 85,036 | 161 | 25,262 | 0.819 |
| esp32_ann_shd_independent_a | 199,486 | 790 | 1,027 | 46,468 | 88,840 | 161 | 25,262 | 0.774 |
| esp32_ann_nmnist_independent_a | 199,494 | 790 | 1,027 | 148,956 | 284,284 | 161 | 25,262 | 0.906 |
| esp32_mnist_b_independent | 199,102 | 502 | 1,027 | 102,236 | 159,274 | 3,873 | 25,246 | 0.865 |
| esp32_mnist_c_independent | 199,070 | 463 | 1,027 | 102,236 | 159,274 | 3,873 | 25,246 | 0.865 |
| esp32_shd_b_independent | 199,102 | 502 | 1,027 | 46,468 | 44,024 | 2,017 | 25,286 | 0.723 |
| esp32_shd_c_independent | 199,078 | 478 | 1,027 | 46,468 | 44,024 | 2,017 | 25,286 | 0.723 |
| esp32_nmnist_b_independent | 199,118 | 498 | 1,027 | 148,956 | 144,524 | 2,017 | 25,246 | 0.876 |
| esp32_nmnist_c_independent | 199,074 | 468 | 1,027 | 148,956 | 144,524 | 2,017 | 25,246 | 0.876 |
| stm32_mnist_b_independent | 812 | 336 | 392 | 102,184 | 56,442 | 3,712 | 69 | 0.972 |
| stm32_mnist_c_independent | 836 | 360 | 392 | 102,184 | 56,442 | 3,712 | 69 | 0.972 |
| stm32_shd_b_independent | 800 | 324 | 392 | 46,416 | 44,080 | 1,856 | 109 | 0.952 |
| stm32_shd_c_independent | 860 | 384 | 392 | 46,416 | 44,080 | 1,856 | 109 | 0.952 |
| stm32_nmnist_b_independent | 816 | 340 | 392 | 148,904 | 144,580 | 1,856 | 69 | 0.985 |
| stm32_nmnist_c_independent | 828 | 352 | 392 | 148,904 | 144,580 | 1,856 | 69 | 0.985 |
| stm32_mnist_a_independent | 10,296 | 6,226 | 392 | 102,408 | 12,544 | 2,920 | 954 | 0.962 |
| stm32_shd_a_independent | 10,292 | 6,226 | 392 | 46,640 | 14,000 | 2,844 | 954 | 0.932 |
| stm32_nmnist_a_independent | 10,292 | 6,226 | 392 | 149,128 | 46,240 | 7,480 | 954 | 0.978 |

大符号可能与相邻符号共享缓冲区，覆盖率 >1 表示存在重叠/别名，因此分项只作上限诊断。

## 独立镜像矩阵

| 平台 | 数据集 | A | B | C |
| --- | --- | --- | --- | --- |
| STM32F407VGT6 | mnist | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |
| STM32F407VGT6 | shd | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |
| STM32F407VGT6 | nmnist | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |
| ESP32-S3 | mnist | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |
| ESP32-S3 | shd | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |
| ESP32-S3 | nmnist | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT | INDEPENDENT_IMAGE_PRESENT |

## 缺口与下一步

- All 18 independent images are now built; no missing-engine image remains.
- B/C resource images are built but not board-measured; A6 resource accounting only.
- Per-image weight / runtime / test-vector byte accounting is complete for all 18 images.
- B/C and STM32 A images are resource-only; board measurement is not part of A6.
- For the three ESP32 A images, a vector-free build variant if the gate requires vectors outside the image.
- Independent verification of build/configuration fingerprints is complete for the 18 images.

工具链（PATH 命中情况；模块/离线路径另列）：
- `arm-none-eabi-gcc`: 缺失
- `arm-none-eabi-size`: 缺失
- `arm-none-eabi-objdump`: 缺失
- `pio`: 缺失
- `platformio`: 缺失
- `esptool.py`: 缺失
- `esptool`: 缺失
- `arm-none-eabi-gcc@STM32CubeIDE`: 可用
- `python:platformio`: 可用
- `python:esptool`: 可用
- `python:serial`: 可用

