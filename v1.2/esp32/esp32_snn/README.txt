CIE6053 · ESP32-S3 / STM32F407 跨架构推理

固件使用原 STM32 的 MNIST INT8 SNN 权重、稠密和跳零 C 内核。
65 组输入与已有的 STM32 实测光栅逐字节一致。每组的参考校验覆盖 10 个输出分数、25 步隐藏脉冲和最终膜电位。
STM32 使用 DWT 周期计数。ESP32-S3 读取执行当前任务的 Xtensa 核的周期计数，交替执行顺序，并排除校验和 UART 输出。计时仍包含 SNN 内核写出逐步隐藏脉冲的成本。

构建配置
PlatformIO 6.1.18，platformio/espressif32 6.12.0，Arduino-ESP32 2.0.17。
目标配置 esp32-s3-devkitc-1，240 MHz，DIO，针对实际确认的 16 MB Flash 芯片。当前实验从内置 Flash 运行。PSRAM 不参与核心推理。
串口为 UART0、115200 8N1。原电脑的 CH343 为 COM8。换电脑后重新核对实际设备和串口。

普通构建可从已解压的本目录执行 pio run。Windows 上若 GCC 报 CreateProcess 错误，可用临时短路径规避。此次本地构建固定了平台和 SDK 版本，省略了项目未使用的 ULP RISC-V 工具链。
烧录前取得板主授权并保存当前 Flash。firmware/ 内四段的烧录地址为 bootloader 0x0000、partitions 0x8000、boot_app0 0xE000、应用 0x10000。
验证时发送 R。measure.ps1 会重复六轮，并要求每组结果与清单哈希一致。
脚本默认使用原实验的 CH343 设备实例。换板时重新验证设备身份后再更新约束。
analyze.py 将读到的周期与 artifacts 中同名 STM32 样本配对。
交付包内 stm32_reference/ 已提供分析所需的三个 STM32 周期 CSV。分析命令示例：

    python esp32_snn/analyze.py esp32_snn esp32_snn/results stm32_reference

refinement/ 包含为 ESP32 独立加密扫描生成的 33 组输入和相应固件。11 个密度各三种位置分布，每种重复四次。新生成的高密度光栅用于缩小 ESP32 断点区间。

    python esp32_snn/analyze_density.py esp32_snn/refinement

prepare_vectors.py 用原 MNIST 数据和 STM32 归档重建光栅，运行时将上级 artifacts 目录加入 PYTHONPATH。
现成的 C 权重和光栅头文件已经包含在本目录中。
