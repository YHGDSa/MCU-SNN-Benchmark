# CIE6053 Final Package v1.2 修复说明（2026-11-28）

本版在 v1.1 基础上处理独立验收报告中的 P0/P1 残留，不修改实验原始数据或结论。

- `recompute_all.py` 已按当前包布局重新执行并生成新的 `recompute_report.json`（10/10 PASS，2026-11-28）。
- 恢复 `acceptance/tier2/` 与 `handoff/` 原始路径镜像，补齐 Tier2 manifest、ESP32 ANN 工程和缺失生成/校验脚本。
- `04_Data/board_runs_2026-11-27/` 与 `05_Firmware/` 的采集/验收脚本补齐 `report_guard.py` 和 `accept_new_board_data.py`；两者可从包内运行，`capture_board.py --help/selftest` 与 `accept_new_board_data.py --help` 已通过。
- `capture_board.py`/`accept_new_board_data.py` 会从包根解析 `acceptance/.../build` 和 `04_Data` captures，不再要求 `board_runs/build` 必须存在。
- 固件 manifest 状态改为 `FLASHED_AND_CAPTURED`（当前 SHA-256 `fa665d63f48bba4228467bbba0f65cabe6c524612e8cc8d562b117e83eb64bbc`）；六套 BIN/ELF SHA-256 与 capture 的 `flash_verify` 保留；capture 引用统一绑定到当前 manifest，原始 004/351 历史哈希与未保留字节在 `STATUS_RECONCILIATION_2026-11-28.md` 中说明。
- STM32 `system_stm32f4xx.c`、`startup_stm32f407xx.s` 和链接脚本已纳入 `handoff/lab_firmware/`。
- 陈旧 `rq5_flash_vs_dram.json` 仅保留 `LEGACY_SUPERSEDED` 指向，原 3-pair 结果放在 `captures/quarantine/`；最终引用为 `rq5_flash_vs_dram_by_kernel.json`。
- `CURRENT_STATUS.json` 增加 `post_campaign_2026_11_27`：ESP32 RQ5 为描述性、STM32 为 runtime/library-only；协议 v1.2 的历史 `UNANSWERED`/`PROVISIONAL` 字段保留并标注为历史基线。
- 清理 `.pyc`/`__pycache__`（重新生成总包清单前）。

验收状态仍为 `ACCEPTED_WITH_CONDITIONAL_TIMING`；A5 仍 PENDING，RQ5 STM32 仍为 runtime/library-only，A2/A4/RQ5 K2 仍为 CONDITIONAL。