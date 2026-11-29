#!/usr/bin/env python3
"""Derive CURRENT_STATUS.json from protocol, audits and amendment chain.

No gate status is hard-coded: every field is read from a source artifact.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_guard import guard_paths as _guard_paths
if __name__ == "__main__":
    _guard_paths(Path(__file__).resolve().parent, ['CURRENT_STATUS.json'])


OUT = Path(__file__).resolve().parent
RUN = OUT / "board_runs_2026-11-26"
ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = ROOT / "acceptance/tier2/tier2_protocol_v1.2.json"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    protocol = load(PROTOCOL)
    a2_audit = load(RUN / "A2_CACHE_HYGIENE_AUDIT.json")
    a4_a3_audit = load(RUN / "A4_A3_CACHE_HYGIENE_AUDIT.json")
    a2_amend = load(RUN / "A2_STATUS_AMENDMENT_2026-11-27.json")
    a4_a3_amend = load(RUN / "A4_A3_STATUS_AMENDMENT_2026-11-27.json")
    a4_source_amend = load(RUN / "A4_A_SOURCE_AMENDMENT_2026-11-27.json")
    a3_dual = load(RUN / "stm32/A3_DUAL_PLATFORM_REPORT.json")
    a4_dual = load(RUN / "stm32/A4_DUAL_PLATFORM_REPORT.json")
    a6 = load(OUT / "a6_resource_inventory.json")
    a3_fine_report = load(RUN / "A3_FINE_SCAN_REPORT.json")

    a4_bc = a4_a3_audit["conclusion"]["A4_BC"]
    a3_full = a4_a3_audit["conclusion"]["A3_full_grid"]
    a3_fine = a4_a3_audit["conclusion"]["A3_fine_scan"]
    a2_timing = a2_audit["a2_full_status_after_audit"]
    a2_output = a2_amend["amended_decision"]["output_equality"]
    a2_affected = [d for d, v in a2_audit["datasets"].items() if v["hygiene_flag"] != "STABLE"]
    signoff = protocol.get("supervisor_signoff") or {}
    authority_status = signoff.get("status") or protocol.get("supervisor_counter_sign") or "UNSIGNED"
    authority_scope = signoff.get("scope") or []
    authority = (
        f"Supervisor {authority_status} on {signoff.get('signed_at', 'unknown date')}; "
        f"scope: {'; '.join(authority_scope) if authority_scope else 'not stated'}; "
        f"not_final_acceptance={str(bool(signoff.get('not_final_acceptance'))).lower()}"
    )

    status = {
        "status_id": "CIE6053-CURRENT-STATUS-2026-11-27",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "derivation": "protocol_v1.2 + A2/A4/A3 audits + amendment chain + A6 inventory",
        "protocol": {
            "version": protocol["protocol_version"],
            "file": "acceptance/tier2/tier2_protocol_v1.2.json",
            "sha256": sha256(PROTOCOL),
            "counter_sign": protocol.get("supervisor_counter_sign"),
            "signoff": protocol.get("supervisor_signoff"),
        },
        "gates": {
            "A2": {
                "output_equality": a2_output,
                "timing": a2_timing,
                "affected": a2_affected,
                "stable": [d for d in ("mnist", "shd", "nmnist") if d not in a2_affected],
                "historical": a2_amend["prior_decision"]["status"] + " / " + a2_amend["prior_decision"]["review_status"],
                "amendment": "A2_STATUS_AMENDMENT_2026-11-27.json",
            },
            "A3": {
                "bracket": a3_dual.get("A3_dual_platform", protocol["gates"]["A3_dual_platform"]),
                "scope": a3_dual.get("A3_gate_scope", protocol["gates"]["A3_gate_scope"]),
                "full_grid_timing": a3_full,
                "fine_scan_timing": a3_fine,
                "nmnist": a3_fine_report["datasets"]["nmnist"]["fine_scan_status"],
                "historical": a3_dual.get("historical_A3_dual_platform_status"),
                "amendment": "A4_A3_STATUS_AMENDMENT_2026-11-27.json",
            },
            "A4": {
                "BC_variable_T": a4_dual.get("A4_full"),
                "BC_by_dataset": a4_bc,
                "ratios_with_A": a4_source_amend["effect"]["A4_AB_AC_ratios"],
                "historical": a4_dual.get("historical_A4_full"),
                "amendment": "A4_A3_STATUS_AMENDMENT_2026-11-27.json",
            },
            "A5": protocol["gates"]["A5"],
            "A6": {
                "gate": a6.get("status_display", a6["status"]) + " / " + a6.get("review_status", ""),
                "scope": a6.get("a6_scope", "RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED"),
                "scope_confirmation": a6.get("scope_confirmation", "PENDING_SUPERVISOR_SCOPE_CONFIRMATION"),
            },
            "RQ5": protocol["rq5"]["status"],
        },
        "amendment_chain": [
            {"file": f"board_runs_2026-11-26/{name}", "sha256": sha256(RUN / name)}
            for name in (
                "A2_CACHE_HYGIENE_AUDIT.json",
                "A2_STATUS_AMENDMENT_2026-11-27.json",
                "A4_A3_CACHE_HYGIENE_AUDIT.json",
                "A4_A3_STATUS_AMENDMENT_2026-11-27.json",
                "A4_A_SOURCE_AMENDMENT_2026-11-27.json",
            )
            if (RUN / name).is_file()
        ],
        "authority": authority,
        "authority_source": "acceptance/tier2/tier2_protocol_v1.2.json#supervisor_signoff",
        "authority_detail": {
            "status": authority_status,
            "signed_at": signoff.get("signed_at"),
            "scope": authority_scope,
            "not_final_acceptance": signoff.get("not_final_acceptance"),
            "signed_remaining": signoff.get("remaining", []),
            "signed_remaining_note": "historical list from the 2026-11-27 signature; see newer board-run manifests for completion",
        },
        "note": "11-26 board reports are historical/amended in place; this file is the derived current gate summary.",
    }
    (OUT / "CURRENT_STATUS.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(status["gates"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()