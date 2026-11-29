#!/usr/bin/env python3
"""Verify A5/A6 preparation outputs, source hashes, and gate boundaries."""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
MANIFEST = OUT_DIR / "prep_manifest.json"
REPORT = OUT_DIR / "verification_report.json"
EXCLUDE = {"prep_manifest.json", "verification_report.json"}
EXCLUDE_DIRS = {"board_runs_2026-11-26", "board_runs_2026-11-27"}  # board runs have their own manifests


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def local_files():
    return sorted(
        p
        for p in OUT_DIR.rglob("*")
        if p.is_file()
        and p.name not in EXCLUDE
        and "__pycache__" not in p.parts
        and not any(part in EXCLUDE_DIRS for part in p.parts)
    )


def write_manifest():
    files = [
        {"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": sha256(p)}
        for p in local_files()
    ]
    data = {
        "manifest_id": "CIE6053-TIER2-A5-A6-PREP-MANIFEST",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "file_count": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)} files={len(files)} bytes={data['total_bytes']}")


def verify_manifest():
    if not MANIFEST.exists():
        return {"status": "FAIL", "reason": "prep_manifest.json missing; run with --write"}
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    missing = []
    mismatch = []
    for entry in m["files"]:
        p = ROOT / entry["path"].replace("\\", "/")
        if not p.exists():
            missing.append(entry["path"])
            continue
        if p.stat().st_size != entry["bytes"] or sha256(p) != entry["sha256"]:
            mismatch.append(entry["path"])
    listed = {e["path"] for e in m["files"]}
    extras = [p.relative_to(ROOT).as_posix() for p in local_files() if p.relative_to(ROOT).as_posix() not in listed]
    return {
        "status": "PASS" if not missing and not mismatch and not extras else "FAIL",
        "declared_files": len(m["files"]),
        "missing": missing,
        "mismatch": mismatch,
        "unlisted_files": extras,
    }


def verify_evidence_index():
    p = OUT_DIR / "evidence_index.json"
    if not p.exists():
        return {"status": "FAIL", "reason": "evidence_index.json missing"}
    idx = json.loads(p.read_text(encoding="utf-8"))
    bad = []
    for entry in idx["frozen_artifacts"] + idx["focused_sources"]:
        fp = ROOT / entry["path"].replace("\\", "/")
        if not fp.exists() or sha256(fp) != entry["sha256"]:
            bad.append(entry["path"])
    return {
        "status": "PASS" if not bad else "FAIL",
        "checked": len(idx["frozen_artifacts"]) + len(idx["focused_sources"]),
        "changed": bad,
        "frozen_manifests": {
            "phase1": idx["frozen_manifests"]["phase1"]["status"],
            "tier2": idx["frozen_manifests"]["tier2"]["status"],
        },
        "claims": idx["claims_checked"],
    }


def verify_outputs():
    checks = {}
    a5 = json.loads((OUT_DIR / "a5_provisional_calibration.json").read_text(encoding="utf-8"))
    checks["a5_gate_pending"] = a5["gate_status"] == "PENDING_CALIBRATION"
    checks["a5_not_claimed_pass"] = (
        a5["provisional"] is True
        and a5.get("posthoc_fit_status", "").startswith("PROVISIONAL")
        and a5["gate_status"] == "PENDING_CALIBRATION"
    )
    ks = a5["key_interval_summary"]
    fc = a5.get("frozen_control_check")
    # C-2: the in-sample number may stay true, but the claim gate must be enforced per series.
    checks["a5_key_interval_in_sample_under_20pct"] = ks["all_series_under_20pct"]
    checks["a5_claim_gate_enforced"] = all(
        c["claim_allowed"]
        == bool(
            c["pass_20pct"]
            and c["pass_20pct_out_of_sample"]
            and (c["frozen_control_directly_measured"] or c["frozen_control_bounded_by_bracket"])
            and c["provenance_status"] != "SUPERSEDED_BY_PHASE1_D05"
        )
        for c in ks["checks"]
    )
    checks["a5_key_interval_fields_present"] = all(
        {"scope", "out_of_sample_loo_max_abs_rel_error", "claim_allowed"} <= set(c)
        for c in ks["checks"]
    )
    # C-1: the D-05 superseded bracket must be labelled and must not drive primary_series.
    checks["a5_superseded_bracket_labelled"] = bool(fc) and fc["superseded_brackets"] == [
        "stm32/mnist/high_density"
    ]
    checks["a5_superseded_series_not_primary"] = all(
        rec["provenance_status"] != "SUPERSEDED_BY_PHASE1_D05"
        for rec in a5["series_analysis"]
        if a5["primary_series"][rec["platform"]][rec["dataset"]] == rec["series"]
    )
    # C-3: every breakpoint is either a valid measurement bracket or explicitly unresolved.
    checks["a5_breakpoint_status_declared"] = all(
        rec["crossing_model"]["breakpoint_status"]
        in ("BRACKETED_BY_MEASUREMENTS", "NOT_RESOLVED_REQUIRES_A3_GRID")
        for rec in a5["series_analysis"]
    )
    checks["a5_extrapolated_r_star_not_claimed"] = not any(
        rec["crossing_model"]["r_star_usable_for_conclusion"]
        for rec in a5["series_analysis"]
        if rec["crossing_model"]["extrapolated_beyond_observed_r"]
    )
    a3_inc = a5.get("a3_control_increment") or {}
    checks["a5_control_interval_measured_on_esp32"] = (
        bool(fc)
        and fc["measurements_in_frozen_control_interval"] == 18
        and len(a3_inc.get("esp32_datasets", {})) == 3
        and "esp32/mnist/a3_control" in fc["series_with_usable_bracket_over_control_interval"]
        and bool(a3_inc.get("crossing_bracket", {}).get("crosses_one"))
    )
    checks["a5_a3_stm32_blocker_disclosed"] = bool(a3_inc) and a3_inc.get("stm32", {}).get("status") == "BLOCKED_HARDWARE_REMOVED_BY_USER"
    micro = a5.get("microkernel_esp32") or {}
    checks["a5_microkernel_esp32_measured"] = (
        bool(micro)
        and len(micro.get("datasets", {})) == 3
        and all(v["model_adequate"] is False for v in micro["datasets"].values())
    )
    checks["a5_microkernel_inadequate_disclosed"] = bool(micro) and not micro.get("model_adequate_all_datasets", True)
    checks["a5_stm32_current_available"] = a5.get("stm32_status") == "AVAILABLE"
    micro_stm = a5.get("microkernel_stm32") or {}
    checks["a5_microkernel_stm32_measured"] = (
        bool(micro_stm)
        and len(micro_stm.get("datasets", {})) == 3
        and all(v["model_adequate"] is False for v in micro_stm["datasets"].values())
    )
    checks["a5_both_platforms_model_inadequate"] = (
        checks["a5_microkernel_esp32_measured"]
        and checks["a5_microkernel_stm32_measured"]
        and a5["status"] == "PARTIAL_BOTH_PLATFORMS_MICROKERNEL_MEASURED_MODEL_INADEQUATE"
    )
    cmp_lm = a5.get("layout_model_comparison") or {}
    checks["a5_stm32_layout_less_sensitive"] = bool(cmp_lm) and all(
        v["stm32_layout_spread_max_ratio"] < v["esp32_layout_spread_max_ratio"] for v in cmp_lm.values()
    )
    lm = a5.get("layout_model") or {}
    checks["a5_layout_model_negative_disclosed"] = (
        bool(lm)
        and lm.get("model_version") == "layout-aware-0.1.0"
        and lm.get("status") == "NEGATIVE_HOLDOUT_NOT_STABLE"
        and lm.get("stability", {}).get("stable") is False
    )
    checks["a5_layout_model_not_claimed"] = bool(lm) and any(
        "not claimed calibrated" in c for c in lm.get("constraints", [])
    )
    esp32_ann = a5["ann_fit"]["esp32"]
    checks["a5_esp32_ann_board_measured"] = (
        esp32_ann["status"] == "BOARD_MEASURED_PROVISIONAL_TWO_PARAMETER_FIT"
        and len(esp32_ann["records"]) == 3
        and all(r["selftest_status"] == "PASS" and r["rounds"] == 6 for r in esp32_ann["records"])
    )
    checks["a5_ca_unidentifiable_marked"] = (
        esp32_ann["cA_cycles"] < 0
        and esp32_ann["cA_status"] == "UNIDENTIFIABLE_NEGATIVE_WITHIN_RESIDUAL"
        and len(esp32_ann["slope_range_cycles_per_synapse"]) == 2
    )
    checks["a5_cross_platform_boundary_present"] = {
        "esp32_ann_slope_cycles_per_synapse",
        "stm32_ann_slope_cycles_per_synapse",
        "runtime_difference",
        "timing_scope_difference",
    } <= set(a5["cross_platform_boundary"])
    checks["a5_board_access_scoped"] = (
        a5["board_access"] == "NONE_FOR_THIS_FIT" and bool(a5.get("project_board_access"))
    )
    a6 = json.loads((OUT_DIR / "a6_resource_inventory.json").read_text(encoding="utf-8"))
    matrix_present = sum(
        1
        for platform in a6["independent_image_matrix"].values()
        for dataset in platform.values()
        for engine in dataset.values()
        if engine["independent_image"] == "INDEPENDENT_IMAGE_PRESENT"
    )
    independent = a6["totals"]["independent_engine_images"]
    # F-1: derive the count from the matrix instead of hardcoding zero; the gate must
    # match the current progress and the status must be PARTIAL while 0 < count < 18.
    checks["a6_independent_count_matches_matrix"] = independent == matrix_present
    checks["a6_gate_matches_progress"] = (
        independent < a6["totals"]["independent_required_total"]
    ) == (a6["gate_status"] == "PENDING_INDEPENDENT_IMAGES")
    checks["a6_state_matches_progress"] = (
        a6["totals"]["independent_progress"] == f"{independent}/18"
        and (
            (independent < 18 and a6["status"].startswith("PARTIAL_") and a6["gate_status"] == "PENDING_INDEPENDENT_IMAGES")
            or (
                independent == 18
                and a6["status"] == "PASS"
                and a6["gate_status"] == "PASS"
                and a6.get("review_status") == "SUPERVISOR_APPROVED"
            )
        )
    )
    approval = OUT_DIR / "board_runs_2026-11-26" / "A6_SUPERVISOR_APPROVAL.json"
    checks["a6_supervisor_approval_valid"] = (
        independent == 18
        and approval.is_file()
        and a6.get("supervisor_approval", {}).get("sha256") == sha256(approval)
        and json.loads(approval.read_text(encoding="utf-8")).get("decision", {}).get("A6") == "PASS"
    )
    checks["a6_esp32_a_images_built"] = all(
        e["evidence_status"] == "BUILT_INDEPENDENT_IMAGE_BOARD_VERIFIED"
        and e.get("independent_image")
        for e in a6["esp32_ann_sources"]
    )
    checks["a6_esp32_bc_images_built"] = all(
        a6["independent_image_matrix"]["ESP32-S3"][d][e]["independent_image"] == "INDEPENDENT_IMAGE_PRESENT"
        for d in ("mnist", "shd", "nmnist") for e in ("B", "C")
    )
    checks["a6_stm32_current_available"] = a6.get("stm32_status") == "AVAILABLE"
    checks["a6_stm32_bc_images_built"] = all(
        a6["independent_image_matrix"]["STM32F407VGT6"][d][e]["independent_image"] == "INDEPENDENT_IMAGE_PRESENT"
        for d in ("mnist", "shd", "nmnist") for e in ("B", "C")
    )
    checks["a6_stm32_a_images_built"] = all(
        a6["independent_image_matrix"]["STM32F407VGT6"][d]["A"]["independent_image"] == "INDEPENDENT_IMAGE_PRESENT"
        for d in ("mnist", "shd", "nmnist")
    )
    checks["a6_stm32_a_status_complete"] = a6.get("stm32_a_images_status") == "COMPLETE"
    checks["a6_board_access_scoped"] = (
        a6["board_access"] == "NONE_FOR_THIS_INVENTORY" and bool(a6.get("project_board_access"))
    )
    a2 = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A2_INTERLEAVED_REPORT.json").read_text(encoding="utf-8")
    )
    required_samples = {"mnist": 16, "shd": 20, "nmnist": 20}
    checks["a2_board_pairing_pass"] = a2["board_pairing_status"] == "PASS"
    checks["a2_supervisor_approved"] = (
        a2.get("historical_A2_full") == "PASS"
        and a2.get("historical_review_status") == "SUPERVISOR_APPROVED"
        and bool(a2.get("supervisor_approval"))
    )
    checks["a2_current_status_conditional"] = (
        a2.get("A2_full") == "CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN"
        and a2.get("review_status") == "AMENDED_PROJECT_OWNER_REVIEW"
    )
    checks["a2_esp32_three_datasets_six_rounds"] = all(
        a2["esp32"][d]["status"] == "PASS"
        and a2["esp32"][d]["samples"] == required_samples[d]
        and a2["esp32"][d]["rounds"] == 6
        for d in required_samples
    )
    checks["a2_esp32_outputs_match"] = all(
        all(
            a2["esp32"][d]["checks"][k]
            for k in ("ann_hashes_match", "ann_input_hashes_match", "snn_hashes_match", "order_sequence")
        )
        for d in required_samples
    )
    checks["a2_stm32_frozen_checks"] = all(
        a2["stm32"][d]["samples"] == required_samples[d]
        and all(a2["stm32"][d]["checks"].values())
        for d in required_samples
    )
    checks["a2_sample_counts_16_20_20"] = bool(a2["checks"]["sample_counts_16_20_20"])
    a2_audit = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A2_CACHE_HYGIENE_AUDIT.json").read_text(encoding="utf-8")
    )
    a2_amendment = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A2_STATUS_AMENDMENT_2026-11-27.json").read_text(encoding="utf-8")
    )
    checks["a2_cache_hygiene_disclosed"] = (
        a2_amendment["amended_decision"]["A2"] == "CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN"
        and a2_audit["datasets"]["shd"]["hygiene_flag"] == "CACHE_CROSSTALK_SUSPECTED"
        and a2_audit["datasets"]["mnist"]["hygiene_flag"] == "STABLE"
        and a2_audit["datasets"]["nmnist"]["hygiene_flag"] == "STABLE"
        and a2.get("timing_hygiene", {}).get("status") == "CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN"
    )
    checks["a2_output_equality_preserved"] = (
        a2["esp32"]["shd"]["checks"]["snn_hashes_match"]
        and a2_amendment["amended_decision"]["output_equality"] == "PASS"
    )
    checks["a2_hygiene_rerun_plan_present"] = (
        OUT_DIR / "board_runs_2026-11-26" / "A2_SHD_HYGIENE_RERUN_PLAN.md"
    ).is_file()
    a3 = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A3_CONTROL_REPORT.json").read_text(encoding="utf-8")
    )
    a3_sets = a3["esp32_datasets"]
    checks["a3_esp32_control_six_rounds_three_layouts"] = all(
        v["status"] == "PASS" and v["rounds"] == 6
        and all(len(p["layouts"]) == 3 for p in v["control_points"].values())
        for v in a3_sets.values()
    )
    checks["a3_esp32_three_datasets"] = set(a3_sets) == {"mnist", "shd", "nmnist"}
    checks["a3_mnist_crossing_bracketed"] = bool(a3_sets["mnist"]["crossing_bracket"]["crosses_one"])
    checks["a3_shd_nmnist_no_crossing_reported"] = (
        not a3_sets["shd"]["crossing_bracket"]["crosses_one"]
        and not a3_sets["nmnist"]["crossing_bracket"]["crosses_one"]
    )
    checks["a3_stm32_historical_blocker_recorded"] = (
        a3["stm32"]["status"] == "BLOCKED_HARDWARE_REMOVED_BY_USER" and a3["checks"]["stm32_control_measured"] is False
    )
    grid = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A3_FULL_GRID_REPORT.json").read_text(encoding="utf-8")
    )
    checks["a3_esp32_14_point_grid_complete"] = (
        grid["ESP32_14_POINT_GRID"] == "COMPLETE"
        and set(grid["datasets"]) == {"mnist", "shd", "nmnist"}
        and all(v["cases"] == 42 and v["densities"] == 14 and v["rounds"] == 6 for v in grid["datasets"].values())
    )
    checks["a3_esp32_full_grid_outputs_equal"] = all(
        v["checks"]["bc_hashes_equal"] and v["checks"]["hash_stable"] for v in grid["datasets"].values()
    )
    checks["a3_full_grid_stm32_blocked"] = grid["stm32_status"] == "BLOCKED_HARDWARE_REMOVED_BY_USER"
    fine = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A3_FINE_SCAN_REPORT.json").read_text(encoding="utf-8")
    )
    checks["a3_fine_scan_three_datasets"] = set(fine["datasets"]) == {"mnist", "shd", "nmnist"}
    checks["a3_fine_scan_four_densities_six_rounds"] = all(
        json.loads((OUT_DIR / "board_runs_2026-11-26" / f"A3_FINE_{d}.json").read_text(encoding="utf-8"))["checks"]["row_count_expected"]
        for d in ("mnist", "shd", "nmnist")
    )
    checks["a3_fine_scan_outputs_equal"] = all(
        json.loads((OUT_DIR / "board_runs_2026-11-26" / f"A3_FINE_{d}.json").read_text(encoding="utf-8"))["checks"]["bc_hashes_equal"]
        for d in ("mnist", "shd", "nmnist")
    )
    checks["a3_fine_scan_mnist_shd_stable"] = fine["datasets"]["mnist"]["stable"] and fine["datasets"]["shd"]["stable"]
    checks["a3_fine_scan_nmnist_layout_dependent"] = not fine["datasets"]["nmnist"]["stable"]
    checks["a3_fine_scan_stm32_blocked"] = fine["stm32_status"] == "BLOCKED_HARDWARE_REMOVED_BY_USER"
    checks["a3_esp32_terminal_status"] = (
        grid["ESP32_A3_FULL"] == "COMPLETE_WITH_NMNIST_UNRESOLVED_LAYOUT_DEPENDENT"
    )
    a4 = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A4_ESP32_REPORT.json").read_text(encoding="utf-8")
    )
    checks["a4_esp32_variable_t_complete"] = (
        a4["ESP32_A4_VARIABLE_T"] == "COMPLETE"
        and a4["A4_board_timing_ESP32"] == "COMPLETE"
        and a4["A4_variable_t_firmware_ESP32"] == "COMPLETE"
    )
    checks["a4_esp32_three_datasets_4T"] = set(a4["datasets"]) == {"mnist", "shd", "nmnist"} and all(
        sorted(v["per_T"], key=int) == ["4", "8", "16", "25"] for v in a4["datasets"].values()
    )
    checks["a4_esp32_outputs_equal_expected"] = all(
        v["checks"]["bc_hashes_equal"] and v["checks"]["all_expected_pass"] for v in a4["datasets"].values()
    )
    checks["a4_esp32_current_dual_status"] = (
        a4["A4_full"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and a4["stm32_status"] == "AVAILABLE"
    )
    checks["a4_esp32_a_source_provisional"] = (
        a4.get("A_cycles_source_status") == "PROVISIONAL_CROSS_FIRMWARE"
        and all(v.get("a_source", {}).get("same_firmware_as_bc") is False for v in a4["datasets"].values())
    )
    checks["a4_bc_ratios_by_dataset"] = (
        a4.get("BC_ratios_status") == "MIXED_SHD_CONDITIONAL"
        and a4.get("BC_ratios_by_dataset", {}).get("mnist") == "PASS"
        and a4.get("BC_ratios_by_dataset", {}).get("shd") == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and a4.get("BC_ratios_by_dataset", {}).get("nmnist") == "PASS"
    )
    a4stm = json.loads((OUT_DIR / "board_runs_2026-11-26" / "stm32" / "A4_STM32_REPORT.json").read_text(encoding="utf-8"))
    a4dual = json.loads((OUT_DIR / "board_runs_2026-11-26" / "stm32" / "A4_DUAL_PLATFORM_REPORT.json").read_text(encoding="utf-8"))
    checks["a4_stm32_variable_t_complete"] = (
        a4stm["A4_STM32_VARIABLE_T"] == "COMPLETE" and set(a4stm["datasets"]) == {"mnist", "shd", "nmnist"}
    )
    checks["a4_stm32_outputs_equal_expected"] = all(
        v["checks"]["bc_hashes_equal"] and v["checks"]["all_expected_pass"] for v in a4stm["datasets"].values()
    )
    checks["a4_dual_supervisor_approved"] = (
        a4dual["A4_dual_evidence"] == "COMPLETE"
        and a4dual.get("historical_A4_dual_status") == "SUPERVISOR_APPROVED"
        and a4dual.get("historical_A4_full") == "PASS"
        and a4dual["A4_dual_status"] == "AMENDED_PROJECT_OWNER_REVIEW"
        and a4dual["A4_full"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
    )
    a4a3 = json.loads(
        (OUT_DIR / "board_runs_2026-11-26" / "A4_A3_CACHE_HYGIENE_AUDIT.json").read_text(encoding="utf-8")
    )
    checks["a4_shd_timing_conditional"] = (
        a4a3["conclusion"]["A4_BC"]["shd"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and a4a3["conclusion"]["A4_BC"]["mnist"] == "PASS"
        and a4a3["conclusion"]["A4_BC"]["nmnist"] == "PASS"
    )
    checks["a3_full_grid_timing_conditional"] = all(
        v == "CONDITIONAL_TIMING" for v in a4a3["conclusion"]["A3_full_grid"].values()
    )
    checks["a3_fine_scan_timing_stable"] = all(
        v == "STABLE" for v in a4a3["conclusion"]["A3_fine_scan"].values()
    )
    stm32 = json.loads((OUT_DIR / "STM32_STATUS.json").read_text(encoding="utf-8"))
    checks["stm32_current_available"] = (
        stm32["status"] == "AVAILABLE"
        and stm32["swd"]["dpidr"] == "0x2ba01477"
        and stm32["backup"]["sha256"].startswith("ca7dc790")
    )
    a3stm = json.loads((OUT_DIR / "board_runs_2026-11-26" / "stm32" / "A3_STM32_REPORT.json").read_text(encoding="utf-8"))
    dual = json.loads((OUT_DIR / "board_runs_2026-11-26" / "stm32" / "A3_DUAL_PLATFORM_REPORT.json").read_text(encoding="utf-8"))
    checks["a3_stm32_complete_with_reported_unresolved"] = (
        a3stm["A3_STM32"] == "COMPLETE_WITH_REPORTED_UNRESOLVED"
        and set(a3stm["datasets"]) == {"mnist", "shd", "nmnist"}
    )
    checks["a3_stm32_outputs_equal"] = all(
        v["checks"]["outputs_equal"] and v["checks"]["six_rounds"] for v in a3stm["datasets"].values()
    )
    checks["a3_stm32_mnist_nmnist_stable_shd_unresolved"] = (
        a3stm["datasets"]["mnist"]["stable"]
        and a3stm["datasets"]["nmnist"]["stable"]
        and not a3stm["datasets"]["shd"]["stable"]
    )
    checks["a3_dual_supervisor_approved"] = (
        dual["A3_dual_platform_evidence"] == "COMPLETE"
        and dual.get("historical_A3_dual_platform_status") == "SUPERVISOR_APPROVED"
        and dual["A3_dual_platform_status"] == "AMENDED_PROJECT_OWNER_REVIEW"
        and dual["A3_dual_platform"] == "PASS_WITH_REPORTED_UNRESOLVED"
    )
    protocol = json.loads((ROOT / "acceptance/tier2/tier2_protocol_v1.2.json").read_text(encoding="utf-8"))
    protocol_md = ROOT / "acceptance/tier2/tier2_protocol_v1.2.md"
    checks["protocol_signed_analysis_only"] = (
        protocol.get("supervisor_counter_sign") == "SIGNED_FOR_TIER2_ANALYSIS_ONLY"
        and protocol.get("supervisor_signoff", {}).get("not_final_acceptance") is True
    )
    checks["protocol_v1.2_present"] = (
        protocol["protocol_version"] == "1.2.0"
        and protocol["rq5"]["status"] == "UNANSWERED"
        and protocol["gates"]["A5"] == "PENDING_CALIBRATION"
        and protocol["document"]["sha256"] == sha256(protocol_md)
        and protocol["gates"]["A4_BC_variable_T"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
    )
    current = json.loads((OUT_DIR / "CURRENT_STATUS.json").read_text(encoding="utf-8"))
    checks["current_status_consistent"] = (
        current["gates"]["A2"]["timing"] == "CONDITIONAL_PASS_PENDING_SHD_CACHE_HYGIENE_RERUN"
        and current["gates"]["A3"]["scope"] == "LAYOUT_SET_SENSITIVITY_ONLY"
        and current["gates"]["A4"]["BC_by_dataset"]["shd"] == "CONDITIONAL_PASS_PENDING_SHD_HYGIENE_RERUN"
        and current["gates"]["A5"] == "PENDING_CALIBRATION"
        and current["gates"]["RQ5"] == "UNANSWERED"
    )
    recompute = json.loads((ROOT / "acceptance/tier2/repro/recompute_report.json").read_text(encoding="utf-8"))
    checks["portable_recompute_pass"] = recompute["status"] == "PASS"
    checks["rq5_unanswered"] = protocol["rq5"]["status"] == "UNANSWERED"
    return checks


def run_self_test():
    proc = subprocess.run(
        [sys.executable, str(OUT_DIR / "a5_microkernel_fit.py"), "--self-test"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "status": "PASS" if proc.returncode == 0 and "SELF-TEST PASS" in proc.stdout else "FAIL",
        "returncode": proc.returncode,
        "stdout": proc.stdout.strip().splitlines()[-3:],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="write prep_manifest.json from current files")
    args = parser.parse_args()
    if args.write:
        write_manifest()
        return
    checks = {
        "prep_manifest": verify_manifest(),
        "evidence_index": verify_evidence_index(),
        "outputs": verify_outputs(),
        "microkernel_fit_self_test": run_self_test(),
    }
    ok = (
        checks["prep_manifest"]["status"] == "PASS"
        and checks["evidence_index"]["status"] == "PASS"
        and all(checks["outputs"].values())
        and checks["microkernel_fit_self_test"]["status"] == "PASS"
    )
    report = {
        "verification_id": "CIE6053-TIER2-A5-A6-PREP-VERIFICATION",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if ok else "FAIL",
        "board_access": "NONE_FOR_THIS_VERIFICATION",
        "project_board_access": "AUTHORIZED_FLASH_AND_SERIAL_IN_2026-11-26_BOARD_RUN",
        "board_access_note": "This verifier hashes artifacts only; the authorized device work is recorded under board_runs_2026-11-26.",
        "checks": checks,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {REPORT.relative_to(ROOT)} status={report['status']}")
    for key, value in checks.items():
        if key in ("prep_manifest", "evidence_index"):
            print(f"  {key}: {value['status']}")
        elif key == "microkernel_fit_self_test":
            print(f"  {key}: {value['status']}")
        else:
            print(f"  {key}: {'PASS' if all(value.values()) else 'FAIL'}")


if __name__ == "__main__":
    main()
