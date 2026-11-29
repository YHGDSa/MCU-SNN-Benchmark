# 状态口径对账（2026-11-28）

本文件解释冻结协议、`CURRENT_STATUS.json` 与 2026-11-27 最终板端验收之间的差异。协议 v1.2 不改写。

## 历史协议字段

`01_Baseline/acceptance/tier2/tier2_protocol_v1.2.json` 是 2026-11-27 的分析基线，以下字段保留历史值：

- `RQ5 = UNANSWERED`
- `A4_ratios_with_A = PROVISIONAL_CROSS_FIRMWARE`
- `A3_dual_platform = PASS_WITH_REPORTED_UNRESOLVED_LAYOUT_SENSITIVITY_ONLY`

这些字段不被解释为“最终双平台 PASS”或“最终数值通过”。

## 当前状态（`CURRENT_STATUS.json` 的 `post_campaign_2026_11_27`）

- 新板端验收：`ACCEPTED_WITH_CONDITIONAL_TIMING`。
- RQ5 ESP32：`ANSWERED_DESCRIPTIVE`；K2 为条件化，K4 稳定。
- RQ5 STM32：`RUNTIME_LIBRARY_ONLY`；portable/X-CUBE-AI 比值 3.280849（CI [3.280734, 3.283263]），不构成数值等价。
- A4：2026-11-27 hygiene 为同固件 A/B/C；历史 2026-11-26 跨固件 A 比值仍为 `PROVISIONAL_CROSS_FIRMWARE`，不进入最终 A/B 主结论。
- A3：终态为 `COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT`；协议字段只表示布局集敏感性。
- A5：`PENDING_CALIBRATION` 不变。

## 签核边界

现有 supervisor 复签仍是 `SIGNED_FOR_TIER2_ANALYSIS_ONLY`，`not_final_acceptance=true`。2026-11-27 新板端验收是分析结果，不冒充新的 supervisor 最终签核。

## 引用边界

- A2 `max_round_range_pct=2.8082` 和 A4 `4.5812` 是 B 引擎轮间极差，不是 C/B 比值 CI 宽度。
- RQ5 K2 中位数 1.687848；单个 case 比值范围 1.0968–12.0848，不能表述为所有样本均匀加速。
- RQ5 K3/K5 各 3 个 case，K0/K1 各 1 个 case，CI 仅作描述性参考。
- STM32 X-CUBE-AI 原始日志有一行截断 boot 文本；CSV 120 行完整，数值不受影响。
- 活动 `captures/rq5_flash_vs_dram.json` 仅是 `LEGACY_SUPERSEDED` 指向；最终引用为 `rq5_flash_vs_dram_by_kernel.json`，旧 3-pair 结果在 `captures/quarantine/`。

## 固件 manifest 链

- 当前规范 manifest：`05_Firmware/FIRMWARE_MANIFEST.json`，SHA-256 `fa665d63f48bba4228467bbba0f65cabe6c524612e8cc8d562b117e83eb64bbc`，状态 `FLASHED_AND_CAPTURED`。
- 2026-11-27 capture 原始引用值为 `0042971260485de7a9affd252e96967d2f53819935a6ddff32df6e27cb73cd54`（A2）和 `351ca631647b41399b89d77f58b362ba96892198a58f072d95e7881b209dc4e5`（A4/RQ5）；这两个历史 manifest 的精确字节未保留。
- 修复时按“重新生成 manifest 并同步 capture 引用”路径，将六个 capture 的 `manifest_sha256` 统一绑定到当前 manifest；六套 BIN/ELF SHA-256 和 capture `flash_verify` 未改变。历史哈希记录在 manifest 的 `manifest_history`。
- 因此当前包的可复核审计链是 capture → `fa66...` manifest → BIN/ELF；不声称保留 004/351 的原始字节。
