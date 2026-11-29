# CIE6053 Tier 2 协议修订 v1.2（2026-11-27）

- 协议 ID：`CIE6053-TIER2-2026-11-27`
- 版本：`1.2.0`，状态：**ACTIVE_FOR_TIER2_ANALYSIS**；supervisor counter-sign **PENDING**
- 基线：`CIE6053_修正版项目书_V2.docx`（SHA-256 `0bc262c398e240f18f7457df0d18a5f11e5fb56ee07ef0fa90821fae5e8aa983`）
- Supervisor counter-sign: **SIGNED_FOR_TIER2_ANALYSIS_ONLY**（2026-11-27）。范围：v1.2 作为 Tier 2 分析基线；A6 资源盘点含向量口径；A2/A4 SHD conditional、A3 布局集敏感性、A5 pending、RQ5 unanswered。**不是项目最终验收通过。**
- 不替代、不改写 Phase 1 `protocol_v1.1.json`（SHA-256 `05b4d2ae01d426c3e2f45ace301cb840a2a8f107264f870e798ff22fe2a2e498`）；本文件只修订 Tier 2 分析口径。

本修订回应 2026-11-27 独立评审。它不新增实验，不改变单次 q31 product rounding、A2 350 例范围或 SHD 1507/T8 delegate limitation；它把已经发生的口径漂移显式登记，并给后续重跑设定前置条件。

## 1. 变更清单

### R1 A3：全随机协议 vs 三模式敏感性

- Phase 1 冻结的是全随机布局断点协议。实际 CONTROL 使用随机散布布局，FULL_GRID/FINE_SCAN 使用三模式（random spread、contiguous、two-block）。
- 因此现有 A3 括号是**布局集敏感性结果**，不是冻结全随机协议的复现。引用时必须同时给出布局集、s/r 范围和数据来源。
- N-MNIST 的“未分辨”仍是合法终态；不得为了给出单一断点而挑选布局。
- 新的 A3 断点主张若要与原协议对齐，必须补全随机布局抽样和 Bootstrap CI；在三模式上得到的数字不得改称“协议原样复现”。

### R2 A2：计时卫生

A2 输出等价性（B/C hash、PASS 行）不受引擎顺序影响；SHD 计时受顺序/缓存状态影响。自 v1.2 起：

- 每个引擎计时前至少一次不计时 warmup；报告 warmup 是否生效（首轮离群）。
- 引擎间必须做缓存分离：失效/刷新相关 cache，或每个引擎独立 boot/固件块计时；不得只靠六种顺序平衡均值。
- 报告每个数据集的轮间极差（max/min 或 (max-min)/median）、B/C 的前驱引擎分层和样本级配对 Bootstrap 95% CI。
- SHD 轮间极差 >1% 或前驱差异 >1% 时，A/B、A/C 只能标为 conditional，不得作为正式结论。
- 同一规则适用于 A4：A4 SHD B/C 轮间极差 5.58%/8.97%（T=4）且顺序差 >1%，B/C 只能标为 conditional。
- 同一规则适用于 A3 全网格：三数据集低/中密度均有 >1% 的轮间极差；A3 高密度细扫稳定，括号只保留在细扫范围。
- 2026-11-27 离线审计已把 A2 状态改为 `CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN`；MNIST/N-MNIST 计时稳定，SHD 待卫生重跑。

### R3 A4：A cycles 来源闭合

- A cycles 必须来自与 B/C 同一固件、同一轮次块，或在报告中显式标为 `PROVISIONAL_CROSS_FIRMWARE`。
- 当前 ESP32 A4 的 A 列来自独立 A-only self-test 固件（`*_selftest_6rounds.json`），不是 A4 B/C 固件。B/C 同固件配对有效；A/B、A/C 不作为正式结论。
- 后续重跑必须记录 `A_source`、固件 SHA、轮次和 warmup；不得把跨固件比值写成硬件/算法结论。

### R4 A5：c1 与模型不充分

- 保留 `layout-aware-0.1.0` 负结果，不重开，不为了通过而追拟合。
- 当前证据只能支持“现有线性/协变量模型不充分”，不能支持“物理 c1 不存在”。三个网络规模（N/H 不同）混入同一回归且缺少规模/归一化交互，是结构性建模缺陷。
- 只有归一化后留出误差 <20%，或给出可复现的消融边界，才允许关闭 A5；否则保持 `PENDING_CALIBRATION`。
- STM32 无 D-Cache 的对照必须作为跨架构机制证据单独报告，不得用 ESP32 的 9.6–12.5× 布局差异代替。

### R5 RQ5：明确未回答

编译/内存位置/向量化归因（RQ5）当前**未回答**：

- 未做权重 `DRAM_ATTR` vs Flash 消融；
- 未做对齐运行库/编译选项对照；
- 未做 cache miss 与分支开销拆分。

最终报告和展示材料必须写“未回答/超出当前证据”，不得用 A/B/C 差异代替 RQ5 结论。

### R6 可移植性与复现

- 新产物不得写入本机绝对路径；路径一律相对项目根，外部归档用 `external://` 别名加 SHA-256。
- 冻结 manifest 不改写；绝对路径通过 `acceptance/tier2/repro/` 的可移植索引和运行期映射处理。
- 交付 `recompute_all.py`（核心重算零第三方依赖）和 `README.md`，并在干净环境执行一次。
- Bootstrap CI、轮间极差、warmup 检查进入核心校验；只校验 JSON 标志位不算通过。

### R7 统计与表述

- 核心比值必须给样本级配对 Bootstrap 95% CI（10000 次，seed 42）。
- 样本内误差必须与 LOO/留出并列；样本内 <20% 不能单独作为通过证据。
- 小样本精度必须标注“类平衡抽样/辅助样本”，不得与全测试集精度并列而不说明。
- “饱和”只能描述实测周期平台，不得推断算法饱和；需给出输入活动/事件数证据。

### R8 文档勘误：N-MNIST 样本数

- `protocol_freeze.md` 写“N-MNIST 10 类各 1 条，共 20 条”自相矛盾；权威 JSON 为 20 条、10 类每类 2 条。
- 本修订以 `protocol_v1.1.json` 的 `size=20`/`classes=2` 为准；冻结文件不改写，勘误仅在此登记。
- SHD 为 20 类各 1 条；MNIST 为既有 16 条，不重采样。

### R9 A4/A3 计时卫生范围

- A4 SHD B/C：`CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN`；MNIST/N-MNIST 稳定。
- A4 A/B、A/C：ESP32 A 来自 A-only self-test，STM32 A 来自冻结 A2 summary；两平台都为 `PROVISIONAL_CROSS_FIRMWARE`。
- A3 全网格三数据集低/中密度计时受轮间/顺序串扰；全网格密度曲线不挂正式结论。
- A3 高密度细扫 B/C 极差 <0.05%，95.0–96.0% 括号保留；N-MNIST 未分辨终态不变。

### R10 A6 门禁范围

- V2 §6.3 的 A6 要求是：A/B/C 各有独立镜像的 Flash/RAM，记录权重、运行库和测试向量占用，合并镜像只报总量；V2 文本没有要求“镜像内不得链接测试向量”。
- 当前 A6 状态记 **PASS / SUPERVISOR_APPROVED（RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED）**（supervisor 2026-11-27 已拍板）：18/18 独立镜像资源盘点 PASS，全部 18 个镜像仍链接测试向量；"不含向量镜像"要求来自项目自己的 `a6_independent_image_plan.md` §3，不是评审加码。若 supervisor 采用更严解释，A6 必须重新打开，不能以备注代替门禁。
- 该口径差异必须在最终报告中显式披露。

## 2. 当前门禁口径（v1.2）

| 项 | 状态 | 说明 |
| --- | --- | --- |
| A2 输出等价 | PASS | B/C hash 与 PASS 行不变 |
| A2 SHD 计时 | CONDITIONAL | 待 warmup/cache 卫生重跑 |
| A3 双平台 | PASS_WITH_REPORTED_UNRESOLVED / LAYOUT_SENSITIVITY_ONLY | 括号仅来自稳定细扫；全网格密度曲线计时 conditional |
| A4 B/C variable-T | CONDITIONAL（SHD） | MNIST/N-MNIST 稳定；SHD 轮间极差 5.58%/8.97% |
| A4 A/B、A/C | PROVISIONAL | ESP32 A 自检固件；STM32 A 冻结 A2 summary |
| A5 | PENDING_CALIBRATION | 模型不充分，c1 未闭合 |
| A6 | PASS / SUPERVISOR_APPROVED（资源盘点口径） | 18/18 独立镜像；含向量镜像，见 R10 |
| RQ5 | UNANSWERED | 未做 cache/内存位置/向量化消融 |

## 3. 后续顺序

1. 离线：完成本修订、可移植复现包、A2 卫生重跑脚本和 Bootstrap CI。
2. 离线：A5 归一化/分数据集重拟合（不追拟合，只检验模型是否充分）。
3. 回板（需再次明确授权）：先 A2 SHD 卫生重跑，再同源 ANN/SNN 与 RQ5 消融；不得跳过前置条件直接宣布 A2/A5 通过。