#!/usr/bin/env python3
"""Portable core recomputation for CIE6053 Tier 2 (stdlib only).

Verifies frozen manifests, A2/A4/A3 timing hygiene, A6 inventory, protocol
hash/gates, and path portability. No board access; writes recompute_report.json.

Usage:
    python recompute_all.py [--root <project-root>]
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import random
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path


def _cli():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--root", default=None)
    ap.add_argument("--report-out", default=None)
    args, _ = ap.parse_known_args()
    return args

_CLI = _cli()
ROOT = Path(_CLI.root).resolve() if _CLI.root else Path(__file__).resolve().parents[3]
REPRO = Path(__file__).resolve().parent
REPORT_OUT = Path(_CLI.report_out).resolve() if _CLI.report_out else REPRO / "recompute_report.json"
BOARD = ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26"
TIER2_MANIFEST = ROOT / "acceptance/tier2/tier2_evidence_manifest.json"
PORTABLE = REPRO / "PORTABLE_EVIDENCE_INDEX.json"
A2_AUDIT = BOARD / "A2_CACHE_HYGIENE_AUDIT.json"
A4_A3_AUDIT = BOARD / "A4_A3_CACHE_HYGIENE_AUDIT.json"
A3_FINE = BOARD / "A3_FINE_SCAN_REPORT.json"
A3_GRID = BOARD / "A3_FULL_GRID_REPORT.json"
A4_REPORTS = {d: BOARD / f"A4_ESP32_{d}.json" for d in ("mnist", "shd", "nmnist")}
A4_CSVS = {d: BOARD / f"A4_ESP32_{d}.csv" for d in ("mnist", "shd", "nmnist")}
A6 = ROOT / "acceptance/tier2/a5_a6_prep/a6_resource_inventory.json"
PROTOCOL_JSON = ROOT / "acceptance/tier2/tier2_protocol_v1.2.json"
PROTOCOL_MD = ROOT / "acceptance/tier2/tier2_protocol_v1.2.md"
PREP_MANIFEST = ROOT / "acceptance/tier2/a5_a6_prep/prep_manifest.json"
BOARD_MANIFEST = BOARD / "board_manifest.json"
EXTERNAL_ENV = "CIE6053_CODEX_ROOT"
N_BOOT = 10000
SEED = 42


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def boot_ci(values):
    rng = random.Random(SEED)
    boots = sorted(statistics.median(rng.choice(values) for _ in values) for _ in range(N_BOOT))
    return [boots[int(0.025 * N_BOOT)], boots[int(0.975 * N_BOOT) - 1]]


def close(a, b, tol=1e-9):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
    return a == b


def load_a4_a3_module():
    path = BOARD / "audit_a4_a3_cache.py"
    spec = importlib.util.spec_from_file_location("audit_a4_a3_cache", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_audit_module():
    path = BOARD / "audit_a2_cache.py"
    spec = importlib.util.spec_from_file_location("audit_a2_cache", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_tier2():
    manifest = json.loads(TIER2_MANIFEST.read_text(encoding="utf-8"))
    bad, missing = [], []
    for item in manifest["files"]:
        path = ROOT / item["path"].replace("\\", "/")
        if not path.is_file():
            missing.append(item["path"])
        elif path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
            bad.append(item["path"])
    return {"status": "PASS" if not bad and not missing else "FAIL",
            "declared": len(manifest["files"]), "missing": missing, "mismatch": bad,
            "manifest_sha256": sha256(TIER2_MANIFEST)}


def resolve_entry(entry):
    if entry["kind"] == "PROJECT":
        return ROOT / entry["locator"].replace("\\", "/")
    if entry["kind"] == "EXTERNAL_CODEX":
        env = os.environ.get(EXTERNAL_ENV)
        return Path(env) / entry["alias"][len("external://codex/"):] if env else None
    return None


def verify_phase1():
    index = json.loads(PORTABLE.read_text(encoding="utf-8"))
    missing, bad, unchecked = [], [], []
    checked = 0
    for entry in index["entries"]:
        path = resolve_entry(entry)
        if path is None:
            unchecked.append(entry["alias"])
            continue
        if not path.is_file():
            missing.append(entry["alias"])
            continue
        checked += 1
        if path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            bad.append(entry["alias"])
    return {"status": "PASS" if not bad and not missing else "FAIL",
            "project_entries": index["counts"]["project"],
            "external_entries": index["counts"]["external"], "checked": checked,
            "unchecked_external": len(unchecked), "external_env_set": bool(os.environ.get(EXTERNAL_ENV)),
            "missing": missing, "mismatch": bad,
            "note": "External Codex archives are optional; set CIE6053_CODEX_ROOT to recheck them."}


def verify_a2():
    audit = load_audit_module()
    stored = json.loads(A2_AUDIT.read_text(encoding="utf-8"))
    recomputed = {ds: audit.audit_dataset(ds) for ds in ("mnist", "shd", "nmnist")}
    mismatches = []
    keys = ("rows", "hygiene_flag", "engine_medians", "engine_medians_pooled",
            "round_range_pct", "predecessor_strata", "B_after_C_minus_after_A",
            "C_after_B_minus_after_A", "round0_cold_start", "ratios")
    for ds, rec in recomputed.items():
        old = stored["datasets"][ds]
        for key in keys:
            if not close(rec[key], old[key]):
                mismatches.append(f"{ds}.{key}")
    return {"status": "PASS" if not mismatches else "FAIL", "mismatches": mismatches,
            "hygiene": {ds: rec["hygiene_flag"] for ds, rec in recomputed.items()},
            "a2_status": stored["a2_full_status_after_audit"],
            "audit_sha256": sha256(A2_AUDIT)}


def a4_stats(rows, T, engine):
    per_sample = {}
    for r in rows:
        if r["T"] == T and r["engine"] == engine:
            per_sample.setdefault(int(r["sample"]), []).append(int(r["cycles"]))
    ranges = []
    for v in per_sample.values():
        med = statistics.median(v)
        ranges.append((max(v) - min(v)) / med * 100.0)
    order = {}
    for r in rows:
        if r["T"] == T and r["engine"] == engine:
            order.setdefault((int(r["sample"]), r["order"]), []).append(int(r["cycles"]))
    by = {}
    for (s, o), v in order.items():
        by.setdefault(s, {})[o] = statistics.median(v)
    diffs = [(d["CB"] - d["BC"]) / d["BC"] * 100.0 for d in by.values() if "BC" in d and "CB" in d]
    return {
        "max_range_pct": max(ranges) if ranges else 0.0,
        "max_abs_order_diff_pct": max(abs(x) for x in diffs) if diffs else 0.0,
    }


def verify_a4():
    audit = json.loads(A4_A3_AUDIT.read_text(encoding="utf-8"))
    report_all = json.loads((BOARD / "A4_ESP32_REPORT.json").read_text(encoding="utf-8"))
    audit_sha = sha256(A4_A3_AUDIT)
    details = {}
    all_ok = True
    hygiene_ok = True
    for ds, csv_path in A4_CSVS.items():
        rows = list(csv.DictReader(csv_path.open(encoding="utf-8-sig")))
        report = json.loads(A4_REPORTS[ds].read_text(encoding="utf-8"))
        by = {}
        for r in rows:
            by.setdefault((int(r["T"]), int(r["sample"]), int(r["round"])), {})[r["engine"]] = r
        hash_ok = all(v["B"]["hash"] == v["C"]["hash"] for v in by.values())
        expected_ok = all(v["B"]["expected"] == "PASS" and v["C"]["expected"] == "PASS" for v in by.values())
        ratio_ok = bmedian_ok = True
        cis, hygiene = {}, {}
        for T in ("4", "8", "16", "25"):
            samples = sorted({int(r["sample"]) for r in rows if r["T"] == T})
            ratios, bmeds, cmeds = [], [], []
            for s in samples:
                b = [int(r["cycles"]) for r in rows if r["T"] == T and int(r["sample"]) == s and r["engine"] == "B"]
                c = [int(r["cycles"]) for r in rows if r["T"] == T and int(r["sample"]) == s and r["engine"] == "C"]
                bm, cm = statistics.median(b), statistics.median(c)
                bmeds.append(bm); cmeds.append(cm); ratios.append(cm / bm)
            rec = report["per_T"][T]
            if abs(statistics.median(ratios) - rec["median_of_C_over_B"]) > 1e-12:
                ratio_ok = False
            if abs(statistics.median(bmeds) - rec["B_median_cycles"]) > 0:
                bmedian_ok = False
            if abs(statistics.median(cmeds) - rec["C_median_cycles"]) > 0:
                bmedian_ok = False
            cis[T] = boot_ci(ratios)
            bs, cs = a4_stats(rows, T, "B"), a4_stats(rows, T, "C")
            flag = max(bs["max_range_pct"], cs["max_range_pct"],
                       bs["max_abs_order_diff_pct"], cs["max_abs_order_diff_pct"]) > 1.0
            hygiene[T] = {"B": bs, "C": cs, "flag": "CONDITIONAL" if flag else "STABLE"}
        source = report.get("a_source", {})
        source_ok = source.get("status") == "PROVISIONAL_CROSS_FIRMWARE" and source.get("same_firmware_as_bc") is False
        expected_status = audit["conclusion"]["A4_BC"][ds]
        status_ok = report.get("timing_hygiene", {}).get("status") == expected_status
        embedded_audit_ok = (
            report.get("timing_hygiene", {}).get("audit_sha256") == audit_sha
            and report_all.get("datasets", {}).get(ds, {}).get("timing_hygiene", {}).get("audit_sha256") == audit_sha
        )
        ci_report_ok = all(
            report_all.get("BC_C_over_B_ci95", {}).get(ds, {}).get(T) == cis[T]
            for T in ("4", "8", "16", "25")
        )
        ds_hygiene_ok = (
            all(h["flag"] == "STABLE" for h in hygiene.values())
            if ds != "shd" else
            any(h["flag"] == "CONDITIONAL" for h in hygiene.values()) and expected_status == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        )
        ok = hash_ok and expected_ok and ratio_ok and bmedian_ok and source_ok and status_ok and embedded_audit_ok and ci_report_ok
        all_ok = all_ok and ok
        hygiene_ok = hygiene_ok and ds_hygiene_ok and status_ok
        details[ds] = {"hash_equal": hash_ok, "expected_pass": expected_ok,
                       "bc_ratio_recomputed": ratio_ok, "medians_recomputed": bmedian_ok,
                       "a_source": source_ok, "timing_status": report.get("timing_hygiene", {}).get("status"),
                       "embedded_audit_sha": embedded_audit_ok, "ci_in_report": ci_report_ok,
                       "expected_timing_status": expected_status, "hygiene": hygiene,
                       "C_over_B_ci95": cis}
    return {"status": "PASS" if all_ok and hygiene_ok else "FAIL",
            "row_status": "PASS" if all_ok else "FAIL",
            "hygiene_status": "PASS" if hygiene_ok else "FAIL",
            "shd_conditional_asserted": all(
                d["hygiene"].get("4", {}).get("flag") == "CONDITIONAL" for d in details.values() if d.get("timing_status", "").startswith("CONDITIONAL")
            ),
            "datasets": details}


def verify_a4_a3_audit():
    audit = json.loads(A4_A3_AUDIT.read_text(encoding="utf-8"))
    a4 = audit["conclusion"]["A4_BC"]
    full = audit["conclusion"]["A3_full_grid"]
    fine = audit["conclusion"]["A3_fine_scan"]
    ok = (
        a4["shd"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and a4["mnist"] == "PASS" and a4["nmnist"] == "PASS"
        and all(v == "CONDITIONAL_TIMING" for v in full.values())
        and all(v == "STABLE" for v in fine.values())
    )
    return {"status": "PASS" if ok else "FAIL", "A4": a4, "A3_full": full, "A3_fine": fine,
            "audit_sha256": sha256(A4_A3_AUDIT)}


def verify_a3_csv():
    audit = json.loads(A4_A3_AUDIT.read_text(encoding="utf-8"))
    fine_report = json.loads(A3_FINE.read_text(encoding="utf-8"))
    mod = load_a4_a3_module()
    details = {}
    ok = True
    for ds in ("mnist", "shd", "nmnist"):
        rec = mod.audit_a3_set(BOARD / f"a3grid_{ds}.csv", BOARD / f"a3fine_{ds}.csv")
        stored = audit["A3"][ds]
        grid_ok = rec["grid"]["datasets"][ds]["flag"] == stored["grid"]["flag"]
        fine_ok = rec["fine"]["datasets"][ds]["flag"] == stored["fine"]["flag"]
        env = rec["fine"]["datasets"][ds]["layout_brackets"]["envelope"]
        stored_env = stored["fine"]["layout_brackets"]["envelope"]
        env_ok = (env is None and stored_env is None) or (
            env and stored_env and env["lower_bp"] == stored_env["lower_bp"]
            and env["upper_bp"] == stored_env["upper_bp"]
            and abs(env["width_pp"] - stored_env["width_pp"]) <= 1e-9
        )
        report_env_ok = (
            abs(fine_report["datasets"][ds]["layout_bracket_envelope_width_pp"] - env["width_pp"]) <= 1e-9
            and fine_report["datasets"][ds]["stable"] == env["stable"]
        ) if env else False
        ds_ok = grid_ok and fine_ok and env_ok and report_env_ok
        ok = ok and ds_ok
        details[ds] = {"grid_flag": rec["grid"]["datasets"][ds]["flag"],
                       "fine_flag": rec["fine"]["datasets"][ds]["flag"],
                       "envelope": env, "ok": ds_ok}
    return {"status": "PASS" if ok else "FAIL", "datasets": details,
            "audit_sha256": sha256(A4_A3_AUDIT)}


def verify_a3():
    report = json.loads(A3_FINE.read_text(encoding="utf-8"))
    grid = json.loads(A3_GRID.read_text(encoding="utf-8"))
    details = {}
    ok = True
    expected = {
        "mnist": ("STABLE", 0.5),
        "shd": ("STABLE", 1.0),
        "nmnist": ("UNRESOLVED_LAYOUT_DEPENDENT", 9.0),
    }
    for ds, rec in report["datasets"].items():
        width = rec.get("layout_bracket_envelope_width_pp")
        stable = rec.get("stable")
        status = rec.get("fine_scan_status")
        exp_status, exp_width = expected[ds]
        ds_ok = status == exp_status and abs(width - exp_width) <= 1e-6
        if ds in ("mnist", "shd"):
            ds_ok = ds_ok and stable is True
        else:
            ds_ok = ds_ok and stable is False
        ok = ok and ds_ok
        details[ds] = {"fine_scan_status": status, "stable": stable,
                       "layout_bracket_envelope_width_pp": width,
                       "density_brackets": len(rec.get("density_brackets", [])),
                       "ok": ds_ok}
    fine_hygiene = report.get("timing_hygiene", {}).get("A3_fine_scan", {})
    full_hygiene = grid.get("timing_hygiene", {}).get("A3_full_grid", {})
    ok = ok and all(v == "STABLE" for v in fine_hygiene.values())
    ok = ok and all(v == "CONDITIONAL_TIMING" for v in full_hygiene.values())
    terminal = report.get("ESP32_A3_FINE_SCAN")
    ok = ok and terminal == "COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT"
    return {"status": "PASS" if ok else "FAIL", "terminal": terminal,
            "datasets": details, "A3_fine_timing": fine_hygiene,
            "A3_full_timing": full_hygiene,
            "protocol_note": "Brackets are three-site layout-set sensitivity from stable fine scan; full-grid curves are conditional."}


def verify_a6():
    inv = json.loads(A6.read_text(encoding="utf-8"))
    ok = (inv["totals"]["independent_engine_images"] == 18 and inv["status"] == "PASS"
          and inv["gate_status"] == "PASS" and inv.get("review_status") == "SUPERVISOR_APPROVED")
    return {"status": "PASS" if ok else "FAIL",
            "independent": inv["totals"]["independent_engine_images"],
            "gate": inv["gate_status"]}


def absolute_paths(obj, path=""):
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.extend(absolute_paths(v, f"{path}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(absolute_paths(v, f"{path}[{i}]"))
    elif isinstance(obj, str) and re.match(r"^[A-Za-z]:[\\/]", obj):
        found.append({"path": path, "value": obj})
    return found


def _count_backslashes(obj):
    if isinstance(obj, dict):
        return sum(_count_backslashes(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_count_backslashes(v) for v in obj)
    if isinstance(obj, str):
        return obj.count("\\")
    return 0


def verify_paths():
    active = [
        PREP_MANIFEST, BOARD_MANIFEST, A6, PORTABLE,
        BOARD / "A4_ESP32_REPORT.json", A4_REPORTS["mnist"], A4_REPORTS["shd"], A4_REPORTS["nmnist"],
        BOARD / "stm32/A4_DUAL_PLATFORM_REPORT.json", BOARD / "stm32/A4_STM32_REPORT.json",
        BOARD / "A2_INTERLEAVED_REPORT.json", BOARD / "A3_FULL_GRID_REPORT.json",
        BOARD / "A3_FINE_SCAN_REPORT.json", BOARD / "stm32/A3_DUAL_PLATFORM_REPORT.json",
        ROOT / "acceptance/tier2/a5_a6_prep/CURRENT_STATUS.json",
        ROOT / "acceptance/tier2/tier2_protocol_v1.2.json",
    ]
    issues = []
    for path in active:
        data = json.loads(path.read_text(encoding="utf-8"))
        abs_hits = absolute_paths(data)
        back = _count_backslashes(data)
        if abs_hits or back:
            issues.append({"file": path.relative_to(ROOT).as_posix(),
                           "absolute": len(abs_hits), "backslashes": back,
                           "examples": abs_hits[:3]})
    # Legacy artifacts are reported, not failed, unless they are in the active set.
    legacy = []
    for path in (ROOT / "acceptance/tier2").rglob("*.json"):
        if path in active:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        n = _count_backslashes(data)
        if n:
            legacy.append({"file": path.relative_to(ROOT).as_posix(), "backslashes": n})
    return {"status": "PASS" if not issues else "FAIL", "issues": issues,
            "active_checked": len(active), "legacy_backslash_files": len(legacy),
            "legacy_examples": sorted(legacy, key=lambda x: x["backslashes"], reverse=True)[:5]}


def verify_protocol():
    if not PROTOCOL_JSON.is_file() or not PROTOCOL_MD.is_file():
        return {"status": "FAIL", "reason": "protocol file missing"}
    data = json.loads(PROTOCOL_JSON.read_text(encoding="utf-8"))
    actual_md = sha256(PROTOCOL_MD)
    ok = (
        data.get("document", {}).get("sha256") == actual_md
        and data.get("gates", {}).get("A2_SHD_timing") == "CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN"
        and data.get("gates", {}).get("A4_BC_variable_T") == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and data.get("gates", {}).get("A3_gate_scope") == "LAYOUT_SET_SENSITIVITY_ONLY"
        and data.get("rq5", {}).get("status") == "UNANSWERED"
        and data.get("supervisor_counter_sign") == "SIGNED_FOR_TIER2_ANALYSIS_ONLY"
        and data.get("supervisor_signoff", {}).get("not_final_acceptance") is True
    )
    return {"status": "PASS" if ok else "FAIL", "sha256": sha256(PROTOCOL_JSON),
            "md_sha256_recorded": data.get("document", {}).get("sha256"),
            "md_sha256_actual": actual_md,
            "supervisor_counter_sign": data.get("supervisor_counter_sign"),
            "gates": data.get("gates")}


def main():
    checks = {
        "tier2_manifest": verify_tier2(),
        "phase1_portable_index": verify_phase1(),
        "a2_cache_audit": verify_a2(),
        "a4_bc_recomputation": verify_a4(),
        "a4_a3_cache_audit": verify_a4_a3_audit(),
        "a3_csv_recomputation": verify_a3_csv(),
        "a3_brackets": verify_a3(),
        "a6_inventory": verify_a6(),
        "path_portability": verify_paths(),
        "protocol_v1.2": verify_protocol(),
    }
    critical = tuple(checks)
    status = "PASS" if all(checks[k]["status"] == "PASS" for k in critical) else "FAIL"
    report = {
        "report_id": "CIE6053-TIER2-RECOMPUTE-2026-11-27",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root_locator": "command-line --root or script-derived project root",
        "board_access": "NONE_FOR_THIS_RECOMPUTATION",
        "status": status,
        "checks": checks,
        "interpretation": {
            "A2": "Output equality unchanged; SHD timing conditional pending cache-hygiene rerun.",
            "A3": "Fine-scan brackets stable; full-grid density curves conditional on SHD/MNIST/N-MNIST timing.",
            "A4": "B/C recomputed; SHD B/C conditional. The 2026-11-27 A4 hygiene run is same-firmware A/B/C; historical 2026-11-26 cross-firmware A ratios remain provisional.",
            "A5": "PENDING_CALIBRATION; physical c1 is not refuted.",
            "RQ5": "Protocol v1.2 baseline is UNANSWERED; the 2026-11-27 final board acceptance records ESP32 flash/DRAM descriptively and STM32 as runtime/library-only.",
        },
    }
    REPORT_OUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": status, "checks": {k: v["status"] for k, v in checks.items()}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
