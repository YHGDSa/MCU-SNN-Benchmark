# CIE6053 Tier 2 可移植复现包（2026-11-27）

本目录只做只读重算，不访问板端、不重写冻结 manifest。

## 快速运行

```bash
python -u 03_Evidence/repro/recompute_all.py --root /path/to/unpacked/package
```

核心脚本只依赖 Python 标准库。`recompute_report.json` 的 `status=PASS`（2026-11-28 重新生成）表示以下项目全部重算一致：

1. Tier 2 冻结 manifest 93/93（size + SHA-256）。
2. Phase 1 可移植索引中的项目内文件（size + SHA-256）；21 个外部 Codex 归档默认标记为 `unchecked_external`。
3. A2 原始串口日志的引擎中位数、前驱分层、轮间极差与 Bootstrap CI。
4. A4 CSV 的 B/C 同固件比值、CI、轮间/顺序卫生、A 来源声明。
5. A3 细扫括号宽度、布局包络、N-MNIST 未分辨终态与细扫 bootstrap CI。
6. A4/A3 缓存审计结论与当前状态（SHD conditional；全网格 conditional；细扫 stable）。
7. A6 18/18 独立镜像、资源盘点口径与无绝对路径。
8. 路径可移植性：prep/board manifest 无绝对路径、无反斜杠。
9. Tier 2 协议 v1.2 的 JSON/Markdown 哈希一致、门禁字段与 RQ5 状态。

## 外部归档

Phase 1 manifest 的 21 条绝对路径全部是外部 Codex 归档，已映射为 `external://codex/...`。默认不重算，因为交接环境不一定有这些文件。需要复核时设置：

```bash
export CIE6053_CODEX_ROOT="/path/to/Codex"   # 其下应有 2026-11-24/jian/...
python -u 03_Evidence/repro/recompute_all.py
```

`PATH_PORTABILITY_AUDIT.json` 列出这 21 条别名、字节数和 SHA-256；原始冻结 manifest 未改写。

## 边界

- `recompute_all.py` 不重跑 A2/A3/A4 板端测量，也不重跑 `generate_inputs.py`。
- A2 SHD 计时仍是 `CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN`；复现通过不等于卫生重跑完成。
- A3 括号是三模式布局集敏感性结果，不是冻结全随机协议复现。
- A4 的 B/C 在 MNIST/N-MNIST 有效，SHD 为 CONDITIONAL。2026-11-27 A4 hygiene 为同固件 A/B/C；2026-11-26 历史 A/B、A/C 仍为跨固件 provisional，不进入最终主结论。
- A3 细扫括号稳定；三数据集全网格低/中密度计时 conditional。
- A5 仍为 PENDING_CALIBRATION。协议 v1.2 的历史 RQ5 字段仍为 UNANSWERED；2026-11-27 最终板端验收将其更新为：ESP32 描述性、STM32 runtime/library-only。A6 为资源盘点口径（含向量）。

## 文件

| 文件 | 作用 |
| --- | --- |
| `build_portable_index.py` / `PORTABLE_EVIDENCE_INDEX.json` | 504 条证据的项目相对/外部别名索引 |
| `PATH_PORTABILITY_AUDIT.json` | 21 条外部绝对路径的映射与哈希 |
| `recompute_all.py` / `recompute_report.json` | 零第三方依赖核心重算 |
| `README.md` | 本说明 |