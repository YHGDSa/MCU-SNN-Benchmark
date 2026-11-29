#!/usr/bin/env python3
"""One-round acceptance for the 2026-11-27 board campaign.

The old 2026-11-26 baseline is read-only and is not reopened.  This script
re-parses every final raw log, re-validates hashes/rows/order, recomputes
round-to-round ranges and paired bootstrap CIs from rows.csv, and verifies the
capture-tree SHA-256 manifest.  It writes a new acceptance report under
`acceptance/` and does not modify any capture or old report.
"""
import argparse
import csv
import hashlib
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE / 'FIRMWARE_MANIFEST.json').exists():
    ROOT = HERE.parent
elif (HERE.parents[1] / '05_Firmware').exists():
    ROOT = HERE.parents[1]
else:
    ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
DATA_RUN = HERE if (HERE / "captures").is_dir() else ROOT / "04_Data/board_runs_2026-11-27"
import capture_board as cb  # noqa: E402
from report_guard import guard_paths  # noqa: E402

FINAL = {
    "A2": ("shd_a2_hygiene", "a2"),
    "A4": ("shd_a4_hygiene_r2", "a4"),
    "RQ5_FLASH": ("shd_rq5_flash", "a5"),
    "RQ5_DRAM": ("shd_rq5_dram", "a5"),
    "STM32_PORTABLE": ("stm32_rq5_portable_r1", "stm32"),
    "STM32_XCUBE": ("stm32_rq5_xcube_r1", "stm32"),
}

REJECTED = {
    "shd_a4_hygiene": "rejected: parser missed A-row input_hash before capture-script fix; 960 rows",
    "shd_a4_hygiene_r1": "rejected: firmware emitted B/C rows in fixed B,C order while order label alternated",
    "stm32_rq5_portable": "rejected: OpenOCD script path not supplied; no target reset/capture",
    "stm32_rq5_xcube": "rejected: X-CUBE-AI init failed with AI_ERROR_CREATE_FAILED/LOCK (CRC clock not enabled)",
    "stm32_rq5_xcube_diag": "diagnostic only: timeout 10 s, boot/init failure observed",
    "stm32_rq5_xcube_diag_r2": "diagnostic only: CRC fixed, but timeout 10 s and serial start truncated",
    "stm32_rq5_xcube_diag_r3": "diagnostic only: timeout 10 s; final image later captured cleanly",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_rows(capture_dir, kind):
    rows = []
    with (capture_dir / "rows.csv").open(encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            row = {}
            for key, value in raw.items():
                if value == "":
                    row[key] = None
                elif key in ("boot", "round", "T", "level", "layout", "cells",
                             "nonzero", "hidden", "cycles", "hash", "input_hash"):
                    row[key] = int(value)
                elif key == "sample" and kind != "a2":
                    row[key] = int(value)
                else:
                    row[key] = value
            row["_seq"] = len(rows)
            rows.append(row)
    return rows


def revalidate(capture_dir, image, kind):
    cap = json.loads((capture_dir / "capture.json").read_text(encoding="utf-8"))
    ctx = cb.load_context(cap["image"], kind)
    segments = []
    for seg in cap["segments"]:
        lines = (capture_dir / seg["log"]).read_text(encoding="utf-8", errors="replace").splitlines()
        parse_kind = "a2_single" if seg["mode"] == "independent" else (
            "a2" if seg["mode"] == "interleaved" else seg["mode"])
        segments.append({
            "label": seg["label"],
            "mode": seg["mode"],
            "boot": seg["boot"],
            "parsed": cb.parse_segment(parse_kind, lines),
        })
    args = type("Args", (), {"boots": 1, "a2_mode": "both"})()
    checks, status, notes = cb.validate(segments, ctx, kind, args)
    return cap, segments, checks, status, notes


def median_pair_pairs(rows, key_fields, numerator, denominator, kernel=None):
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if kernel is not None and r.get("kernel") != kernel:
            continue
        key = tuple(r[f] for f in key_fields)
        groups[key][r["engine"]].append(r["cycles"])
    pairs = []
    for key, engines in groups.items():
        if numerator in engines and denominator in engines:
            a = statistics.median(engines[numerator])
            b = statistics.median(engines[denominator])
            pairs.append((a, b))
    return pairs


def ratio_record(pairs):
    if not pairs:
        return None
    return {
        "pairs": len(pairs),
        "median_of_paired_ratios": statistics.median([a / b for a, b in pairs]),
        "ratio_of_medians": statistics.median([a for a, _ in pairs]) /
                            statistics.median([b for _, b in pairs]),
        "bootstrap_ci95": cb.bootstrap_ratio_ci(pairs),
    }


def ci(rec):
    lo, hi = rec["bootstrap_ci95"]["median_of_paired_ratios"]
    return f"[{lo:.6f}, {hi:.6f}]"


def max_round_range(timing_group):
    if isinstance(timing_group, dict) and timing_group.get("round_range_pct") is not None:
        return timing_group["round_range_pct"]
    vals = [v["round_range_pct"] for v in timing_group.values()
            if isinstance(v, dict) and v.get("round_range_pct") is not None]
    return max(vals) if vals else None


def verify_capture_manifest(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = []
    mismatch = []
    for entry in data["files"]:
        p = DATA_RUN / "captures" / entry["path"]
        if not p.is_file():
            missing.append(entry["path"])
        elif p.stat().st_size != entry["bytes"] or sha256(p) != entry["sha256"]:
            mismatch.append(entry["path"])
    return {
        "file": path.name,
        "sha256": sha256(path),
        "declared_files": len(data["files"]),
        "missing": missing,
        "mismatch": mismatch,
        "status": "PASS" if not missing and not mismatch else "FAIL",
    }


def rejected_records():
    out = {}
    for name, reason in REJECTED.items():
        p = DATA_RUN / "captures" / name / "capture.json"
        if not p.is_file():
            out[name] = {"path": f"captures/{name}", "capture_status": "MISSING",
                         "rows": 0, "reason": reason, "used_as_evidence": False}
            continue
        cap = json.loads(p.read_text(encoding="utf-8"))
        out[name] = {
            "path": f"captures/{name}",
            "capture_status": cap.get("status"),
            "rows": len(cap.get("rows", [])),
            "reason": reason,
            "used_as_evidence": False,
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DATA_RUN / "acceptance"))
    ap.add_argument("--allow-overwrite", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    guard_paths(out, ["*.json", "*.md"])

    manifest = verify_capture_manifest(DATA_RUN / "CAPTURES_MANIFEST.json")
    report = {
        "acceptance_id": "CIE6053-NEW-BOARD-DATA-2026-11-27",
        "generated_at": now(),
        "scope": "only the 2026-11-27 campaign; the 2026-11-26 baseline is not reopened",
        "tool_sha256": sha256(DATA_RUN / "capture_board.py"),
        "capture_manifest": manifest,
        "captures": {},
        "rejected_captures": rejected_records(),
        "notes": [],
    }

    summaries = {}
    for label, (name, kind) in FINAL.items():
        cdir = DATA_RUN / "captures" / name
        cap, segments, checks, status, notes = revalidate(cdir, name, kind)
        rows = read_rows(cdir, kind)
        timing = cb.timing_report(rows, kind)
        timing_flags = cb.hygiene_flags(timing)
        summaries[label] = {
            "path": f"captures/{name}",
            "image": cap["image"],
            "capture_status": cap["status"],
            "revalidated_status": status,
            "revalidated_checks": checks,
            "revalidated_notes": notes,
            "rows": len(rows),
            "timing_hygiene": "CONDITIONAL" if timing_flags else "STABLE",
            "timing_flags": timing_flags,
            "timing": timing,
            "firmware_sha256": cap["firmware"]["bin_sha256"],
            "identity": cap["identity"].get("mac") or cap["identity"].get("uid"),
            "boot": cap["boot"],
        }
        report["captures"][label] = summaries[label]

    # Independent ratio/CI recomputation from rows.csv.
    a2_rows = read_rows(DATA_RUN / "captures/shd_a2_hygiene", "a2")
    a4_rows = read_rows(DATA_RUN / "captures/shd_a4_hygiene_r2", "a4")
    stm_rows = read_rows(DATA_RUN / "captures/stm32_rq5_portable_r1", "stm32")
    xcu_rows = read_rows(DATA_RUN / "captures/stm32_rq5_xcube_r1", "stm32")
    flash_rows = read_rows(DATA_RUN / "captures/shd_rq5_flash", "a5")
    dram_rows = read_rows(DATA_RUN / "captures/shd_rq5_dram", "a5")

    a2_inter = [r for r in a2_rows if r["mode"] == "interleaved"]
    a4_by_T = {}
    for T in (4, 8, 16, 25):
        sub = [r for r in a4_rows if r["T"] == T]
        a4_by_T[str(T)] = {
            "C_over_B": ratio_record(median_pair_pairs(sub, ["sample"], "C", "B")),
            "A_over_B": ratio_record(median_pair_pairs(sub, ["sample"], "A", "B")),
            "A_over_C": ratio_record(median_pair_pairs(sub, ["sample"], "A", "C")),
        }
    rq5_pairs = {}
    for kernel in ("K0_empty", "K1_C_zero", "K2_C_cells", "K3_C_real", "K4_B_dense", "K5_A_ann"):
        # Aggregate each level/layout/sample over rounds, then pair
        # flash-vs-DRAM by that key.  This is the same estimator used by
        # `capture_board.py compare --group-key`.
        f = [r for r in flash_rows if r["kernel"] == kernel]
        d = [r for r in dram_rows if r["kernel"] == kernel]
        rq5_pairs[kernel] = cb.compare_subset(f, d, ["level", "layout", "sample"])
    # STM32 captures also have one engine each; pair medians by sample.
    pmed = {r["sample"]: r["cycles"] for r in stm_rows}
    xmed = {r["sample"]: r["cycles"] for r in xcu_rows}
    stm_pairs = [(pmed[s], xmed[s]) for s in sorted(set(pmed) & set(xmed))]

    report["recomputed"] = {
        "A2_interleaved": {
            "C_over_B": ratio_record(median_pair_pairs(a2_inter, ["sample"], "C", "B")),
            "A_over_B": ratio_record(median_pair_pairs(a2_inter, ["sample"], "A", "B")),
            "A_over_C": ratio_record(median_pair_pairs(a2_inter, ["sample"], "A", "C")),
            "A_max_round_range_pct": max_round_range(summaries["A2"]["timing"]["interleaved"]["A"]),
            "B_max_round_range_pct": max_round_range(summaries["A2"]["timing"]["interleaved"]["B"]),
            "C_max_round_range_pct": max_round_range(summaries["A2"]["timing"]["interleaved"]["C"]),
        },
        "A4_by_T": a4_by_T,
        "A4_max_round_range_pct": max_round_range(summaries["A4"]["timing"]["by_engine"]),
        "RQ5_by_kernel": rq5_pairs,
        "RQ5_K2_round_range_pct": summaries["RQ5_FLASH"]["timing"]["by_kernel"]["K2_C_cells"]["round_range_pct"],
        "RQ5_K4_round_range_pct": summaries["RQ5_FLASH"]["timing"]["by_kernel"]["K4_B_dense"]["round_range_pct"],
        "STM32_runtime": ratio_record(stm_pairs),
        "STM32_portable_median": statistics.median(pmed.values()) if pmed else None,
        "STM32_xcube_median": statistics.median(xmed.values()) if xmed else None,
    }

    # Gate conclusions: data integrity and timing hygiene are separate.
    a2_range = max(
        report["recomputed"]["A2_interleaved"]["B_max_round_range_pct"],
        report["recomputed"]["A2_interleaved"]["C_max_round_range_pct"],
    )
    a4_range = report["recomputed"]["A4_max_round_range_pct"]
    k2_range = report["recomputed"]["RQ5_K2_round_range_pct"]
    k4_range = report["recomputed"]["RQ5_K4_round_range_pct"]
    a2_ok = summaries["A2"]["revalidated_status"] == "PASS"
    a4_ok = summaries["A4"]["revalidated_status"] == "PASS"
    a4_engines = {r["engine"] for r in a4_rows}
    rq5_ok = all(summaries[k]["revalidated_status"] == "PASS"
                 for k in ("RQ5_FLASH", "RQ5_DRAM"))
    report["gates"] = {
        "A2": {
            "output_equality": "PASS" if a2_ok else "FAIL",
            "timing": "CONDITIONAL" if a2_range and a2_range > 1.0 else "STABLE",
            "max_round_range_pct": a2_range,
            "same_firmware_A_B_C": a2_ok,
            "C_over_B_median": report["recomputed"]["A2_interleaved"]["C_over_B"]["median_of_paired_ratios"],
        },
        "A4": {
            "output_equality": "PASS" if a4_ok else "FAIL",
            "timing": "CONDITIONAL" if a4_range and a4_range > 1.0 else "STABLE",
            "max_round_range_pct": a4_range,
            "same_firmware_A_B_C": a4_ok and a4_engines == {"A", "B", "C"},
            "A_engine_present": "A" in a4_engines,
        },
        "RQ5_ESP32": {
            "integrity": "PASS" if rq5_ok else "FAIL",
            "K2_flash_over_dram": report["recomputed"]["RQ5_by_kernel"]["K2_C_cells"]["median_of_paired_ratios"],
            "K4_flash_over_dram": report["recomputed"]["RQ5_by_kernel"]["K4_B_dense"]["median_of_paired_ratios"],
            "K2_round_range_pct": k2_range,
            "K4_round_range_pct": k4_range,
            "status": "ANSWERED_DESCRIPTIVE" if k2_range is not None else "INCOMPLETE",
            "hygiene": "CONDITIONAL" if k2_range and k2_range > 1.0 else "STABLE",
        },
        "RQ5_STM32": {
            "integrity": "PASS_WITH_NOTES" if all(
                summaries[k]["revalidated_status"] == "PASS_WITH_NOTES"
                for k in ("STM32_PORTABLE", "STM32_XCUBE")) else "FAIL",
            "portable_median_cycles": report["recomputed"]["STM32_portable_median"],
            "xcube_median_cycles": report["recomputed"]["STM32_xcube_median"],
            "portable_over_xcube": report["recomputed"]["STM32_runtime"]["median_of_paired_ratios"],
            "scope": "RUNTIME_LIBRARY_ONLY",
            "numerical_equivalence": "NOT_CLAIMED",
            "note": "same 20 SHD inputs; model exports differ; output hashes are stable within sample but are not compared as equivalence",
        },
    }
    report["status"] = "ACCEPTED_WITH_CONDITIONAL_TIMING" if (
        all(v["revalidated_status"] in ("PASS", "PASS_WITH_NOTES")
            for v in report["captures"].values())
        and manifest["status"] == "PASS"
    ) else "FAIL"
    report["notes"] = [
        "A2 SHD timing remains CONDITIONAL: interleaved B/C round ranges exceed 1%.",
        "A4 SHD timing remains CONDITIONAL across engine medians; A/B/C are now same-firmware with actual execution order emitted.",
        "RQ5 ESP32 K2 (cell-driven sparse) remains CONDITIONAL in round range; K4 dense is stable.",
        "RQ5 STM32 is accepted only as a runtime/library timing comparison; no numerical-equivalence claim.",
        "Rejected diagnostic/failed captures remain in the capture tree and are not used as evidence.",
        "This acceptance does not change A5 PENDING_CALIBRATION or any 2026-11-26 baseline conclusion.",
    ]

    out_json = out / "NEW_BOARD_DATA_ACCEPTANCE_2026-11-27.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# New board data acceptance (2026-11-27)",
        "",
        f"Status: **{report['status']}**",
        "",
        f"Capture manifest: `{manifest['status']}` ({manifest['declared_files']} files)",
        "",
        "## Final captures",
        "",
        "| gate | capture | status | timing | rows |",
        "|---|---|---|---|---:|",
    ]
    for label, s in report["captures"].items():
        lines.append(f"| {label} | `{s['path']}` | {s['revalidated_status']} | {s['timing_hygiene']} | {s['rows']} |")
    lines += ["", "## Recomputed timing", "",
              "| item | ratio | bootstrap 95% CI | round range % |", "|---|---:|---|---:|",
              f"| A2 interleaved C/B | {report['recomputed']['A2_interleaved']['C_over_B']['median_of_paired_ratios']:.6f} | "
              f"{ci(report['recomputed']['A2_interleaved']['C_over_B'])} | "
              f"{max(report['recomputed']['A2_interleaved']['B_max_round_range_pct'], report['recomputed']['A2_interleaved']['C_max_round_range_pct']):.4f} |",
              f"| A2 interleaved A/B | {report['recomputed']['A2_interleaved']['A_over_B']['median_of_paired_ratios']:.6f} | "
              f"{ci(report['recomputed']['A2_interleaved']['A_over_B'])} | - |",
              f"| A2 interleaved A/C | {report['recomputed']['A2_interleaved']['A_over_C']['median_of_paired_ratios']:.6f} | "
              f"{ci(report['recomputed']['A2_interleaved']['A_over_C'])} | - |",
              "", "### A4 C/B by T", "",
              "| T | C/B | 95% CI | A/B | 95% CI |", "|---:|---:|---|---:|---|"]
    for T, rec in report["recomputed"]["A4_by_T"].items():
        cb_rec, ab_rec = rec["C_over_B"], rec["A_over_B"]
        lines.append(f"| {T} | {cb_rec['median_of_paired_ratios']:.6f} | {ci(cb_rec)} | "
                     f"{ab_rec['median_of_paired_ratios']:.6f} | {ci(ab_rec)} |")
    lines += ["", "### RQ5 flash/DRAM by kernel", "",
              "| kernel | flash/DRAM | 95% CI | round range % |", "|---|---:|---|---:|"]
    for kernel, rec in report["recomputed"]["RQ5_by_kernel"].items():
        lines.append(f"| {kernel} | {rec['median_of_paired_ratios']:.6f} | {ci(rec)} | "
                     f"{rec.get('round_range_pct', 0.0):.4f} |")
    lines += ["", "### STM32 runtime", "",
              "| portable/xcube | 95% CI | portable median | xcube median | scope |",
              "|---:|---|---:|---:|---|",
              f"| {report['recomputed']['STM32_runtime']['median_of_paired_ratios']:.6f} | "
              f"{ci(report['recomputed']['STM32_runtime'])} | "
              f"{report['recomputed']['STM32_portable_median']:.0f} | "
              f"{report['recomputed']['STM32_xcube_median']:.0f} | runtime/library only; no numerical equivalence |",
              "", "## Gates", ""]
    for gate, g in report["gates"].items():
        lines.append(f"- **{gate}**: `{json.dumps(g, ensure_ascii=False)}`")
    lines += ["", "## Rejected / diagnostic captures", "",
              "| capture | status | rows | reason |", "|---|---|---:|---|"]
    for name, rec in report["rejected_captures"].items():
        lines.append(f"| `{rec['path']}` | {rec['capture_status']} | {rec['rows']} | {rec['reason']} |")
    lines += ["", "## Notes", ""] + [f"- {n}" for n in report["notes"]] + [""]
    (out / "NEW_BOARD_DATA_ACCEPTANCE_2026-11-27.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "manifest": manifest["status"],
                      "gates": report["gates"]}, ensure_ascii=False, indent=2))
    if report["status"] == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()