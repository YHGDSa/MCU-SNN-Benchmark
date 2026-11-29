# 对 2026-11-27 Antigravity 复审意见的处置（2026-11-27）

结论：复审的 4 类新问题中，A 类离线硬伤全部修复；B 类只做了 A6 口径披露，未做 A5 归一化重拟合；C 类回板项未执行。以下逐条记录。

## 1. 已修复

### 1.1 A4 SHD / A3 全网格缓存串扰（采纳）

独立重算确认：

- A4 SHD：T=4 B 极差 5.576%、C 8.965%；BC/CB 顺序差 B 2.574%、C 1.534%；T=8/16/25 的 B/C 极差仍 2.07–4.83%。
- A4 MNIST/N-MNIST：全 T 极差 <0.67%。
- A3 全网格：三数据集低/中密度均有 >1% 极差（SHD B 7.914%、C 6.866%；MNIST C 4.105%；N-MNIST C 3.616%），分别有 19/42、13/42 等用例超阈值。
- A3 高密度细扫：B/C 极差 <0.05%，95.0–96.0% 括号稳定。

处置：

- 新增 `board_runs_2026-11-26/A4_A3_CACHE_HYGIENE_AUDIT.json/.md`。
- A4 ESP32 状态改为 `CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN`；SHD B/C conditional，MNIST/N-MNIST 仍 PASS。
- A3 全网格密度曲线标为 `CONDITIONAL_TIMING`；细扫括号保留，并明确 `LAYOUT_SENSITIVITY_ONLY`。
- 历史 A4/A3 审批字段保留为 `historical_*`；当前状态汇总到 `CURRENT_STATUS.json`。

### 1.2 协议 JSON/Markdown 哈希失配（采纳）

- 重新计算并写入 `tier2_protocol_v1.2.json.document.sha256`，与磁盘 `.md` 一致。
- `recompute_all.py` 现在直接校验 `.md` 实际 SHA-256，不再只哈希 JSON。
- 协议新增 R9（A4/A3 卫生范围）和 R10（A6 资源盘点口径）。

### 1.3 `recompute_all.py` 校验漏洞（采纳）

- 增加 `--root` 参数，可在交接目录运行。
- `verify_a3()` 改读 `fine_scan_status`、`layout_bracket_envelope_width_pp`、`stable`；N-MNIST 9.0pp 未分辨不会被漏检。
- `verify_a2()` 增加 `round_range_pct`、B/C 前驱分层、C after B/A、首位分层、round 0 冷启动、9 组 Bootstrap CI 的逐项比对。
- `verify_a4()` 增加轮间极差与 BC/CB 顺序差；SHD conditional 状态与审计文件逐项核对。
- 新增 `a4_a3_cache_audit`、`path_portability`、`protocol` 哈希检查。
- Bootstrap 分位统一为 `[int(0.025*n), int(0.975*n)-1]`。
- A3 细扫按密度给出配对 Bootstrap 95% CI；A4 的 C/B CI 写入 `A4_ESP32_REPORT.json`。

### 1.4 路径可移植性（采纳）

- `prep_manifest.json`、`board_manifest.json` 全部改为 POSIX 路径；`verify_prep.py` 读取时兼容反斜杠。
- `a6_resource_inventory.json` 的 4 条本机绝对路径改为工具标签（如 `14.3.1 (STM32CubeIDE 2.2.0)`、`platformio (installed)`）。
- `PORTABLE_EVIDENCE_INDEX.json` 的 source manifest 路径改为 POSIX。
- `recompute_report.json` 不再写入本机绝对 root。

### 1.5 状态矛盾与注释（采纳）

- README 删除“18/18”与“仍为合并镜像”并存；A6 改为资源盘点口径并链接 R10。
- `verification_report` 的 STM32 字段改为 `a3_stm32_historical_status`/`current_status`、`a5_microkernel_stm32_historical_status`/`current_status`。
- `capture_a4.py`、`summarize_a4.py` 中“A cycles from A2”的旧注释改为 A-only self-test。
- 新增 `CURRENT_STATUS.json` 作为当前门禁唯一汇总；11-26 报告保留历史字段。

### 1.6 STM32 A 来源（采纳）

- `A4_STM32_REPORT.json` 增加 `a_source_by_dataset`：STM32 A 来自冻结 A2 `summary.csv`，与 A4 B/C 非同固件。
- 双平台 A4 与 `A4_A_SOURCE_AMENDMENT` 同步标注两平台 A 比值均为 provisional。

## 2. 部分处理 / 未执行

### 2.1 11-26 报告原地覆写（部分缓解，未完全回滚）

已保留 `historical_A2_full`、`historical_review_status`、`historical_A4_full`、`historical_A4_dual_status`，并新增 `CURRENT_STATUS.json`。没有原始 11-26 字节副本，无法无损回滚；后续生成器应默认拒绝覆盖已签发报告。

### 2.2 A6 “无向量镜像”（supervisor 已拍板，不改 PASS）

Supervisor 2026-11-27 接受 `RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED` 口径：V2 §6.3 只要求独立镜像并记录权重、运行库和测试向量占用，未禁止镜像内链接向量。A6 维持 PASS，不重建无向量镜像；最终报告披露向量占用与 Arduino 基线。决定记录在 `A6_SCOPE_DECISION_2026-11-27.json`。

### 2.3 A5 归一化重拟合（已完成，仍不充分）

`A5_REFIT_2026-11-27.json/.md` 已按分数据集与 N/H 规模交互重拟合：ESP32 max 50–80%，STM32 2–3%；合并加入规模交互后 LODO 仍高（ESP32 N-MNIST 55×，STM32 17×）。结论仍是模型不充分，A5 保持 PENDING_CALIBRATION；没有为通过而追拟合。

### 2.4 回板卫生重跑与 RQ5（未做）

A2/A4 SHD 与 A3 低/中密度需一次授权后的 SHD 卫生重跑；RQ5 的 cache/内存位置/向量化消融仍未回答。未进行任何烧录、串口或复位。

## 3. 当前验证

- `verify_prep.py`：PASS（20 个 prep 文件、Phase 1 411/411、Tier 2 93/93）。
- `recompute_all.py --root ...`：PASS（9 项检查，含 A2/A4/A3 统计与 CI、路径、协议哈希）。
- `board_manifest`：PASS（914 文件）。
- 当前门禁：A2 SHD conditional；A3 括号 sensitivity-only / 全网格 conditional；A4 SHD B/C conditional；A5 pending；A6 PASS 资源盘点口径；RQ5 unanswered。