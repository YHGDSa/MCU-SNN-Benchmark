#!/usr/bin/env python3
"""A5 microkernel fitter (ready for authorized measurements).

Reads a microkernel CSV described by a5_calibration_protocol.md, fits a, b, c0+R,
c1 and ANN aA/cA, and reports predicted/measured/absolute/relative errors and
residuals. It does not measure anything itself. Use --self-test to verify the
pipeline on synthetic in-memory data (no files written, not evidence).
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from report_guard import guard_paths

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
DIMS = {
    "mnist": {"N": 784, "H": 128, "O": 10},
    "shd": {"N": 700, "H": 64, "O": 20},
    "nmnist": {"N": 2312, "H": 64, "O": 10},
}
REQUIRED_COLUMNS = [
    "platform",
    "dataset",
    "clock_hz",
    "kernel",
    "round",
    "order",
    "cells",
    "steps",
    "cycles",
]
C_KERNELS = {"C_zero", "C_cells"}
SUPPORTED_KERNELS = {"K0_empty", "C_zero", "C_cells", "B_dense", "A_ann"}
# V2 §5.2 有效冻结对照区间（见 CORRECTIONS_2026-11-26.md C-1）。
# 每步占用输入格 cells = r*N，故对照窗口对应 cells in [0.975*N, 0.980*N]。
FROZEN_CONTROL_INTERVAL = (0.975, 0.980)


def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return None
    return vals[n // 2] if n % 2 else 0.5 * (vals[n // 2 - 1] + vals[n // 2])


def percentile(values, q):
    vals = sorted(values)
    pos = (len(vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def read_rows(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"missing columns: {missing}")
        rows = []
        for raw in reader:
            kernel = raw["kernel"].strip()
            if kernel not in SUPPORTED_KERNELS:
                raise ValueError(f"unsupported kernel {kernel!r}")
            rows.append(
                {
                    "platform": raw["platform"].strip(),
                    "dataset": raw["dataset"].strip(),
                    "clock_hz": int(float(raw["clock_hz"])),
                    "kernel": kernel,
                    "round": int(float(raw["round"])),
                    "order": raw.get("order", "").strip(),
                    "cells": int(float(raw["cells"])),
                    "steps": int(float(raw["steps"])),
                    "cycles": float(raw["cycles"]),
                    "weights_sha256": raw.get("weights_sha256", "").strip(),
                    "kernel_sha256": raw.get("kernel_sha256", "").strip(),
                    "output_fnv1a": raw.get("output_fnv1a", "").strip(),
                }
            )
        return rows


def group(rows):
    out = defaultdict(lambda: defaultdict(list))
    for row in rows:
        out[row["platform"]][row["dataset"]].append(row)
    return out


def ols_multi(x, y):
    coef, _, rank, _ = np.linalg.lstsq(np.asarray(x, dtype=float), np.asarray(y, dtype=float), rcond=None)
    pred = np.asarray(x, dtype=float) @ coef
    residual = np.asarray(y, dtype=float) - pred
    return coef, pred, residual, int(rank)


def fit_platform(platform, datasets):
    k0 = []
    for dataset, rows in datasets.items():
        k0.extend(r["cycles"] for r in rows if r["kernel"] == "K0_empty")
    k0_cycles = median(k0) if k0 else 0.0
    result = {"platform": platform, "k0_cycles": k0_cycles, "datasets": {}, "gate_reasons": []}
    b_points = []
    a_points = []
    for dataset, rows in datasets.items():
        if dataset not in DIMS:
            raise ValueError(f"unknown dataset {dataset!r}")
        dims = DIMS[dataset]
        m_syn = dims["N"] * dims["H"] + dims["H"] * dims["O"]
        c_rows = [r for r in rows if r["kernel"] in C_KERNELS]
        b_rows = [r for r in rows if r["kernel"] == "B_dense"]
        a_rows = [r for r in rows if r["kernel"] == "A_ann"]
        entry = {
            "dimensions": dims,
            "M": m_syn,
            "c_fit": None,
            "b_median_cycles": median([r["cycles"] for r in b_rows]) if b_rows else None,
            "a_median_cycles": median([r["cycles"] for r in a_rows]) if a_rows else None,
            "kernels_present": sorted({r["kernel"] for r in rows}),
        }
        steps_value = None
        if c_rows:
            steps = {r["steps"] for r in c_rows}
            if len(steps) != 1:
                entry["c_fit_error"] = f"C rows use multiple steps {sorted(steps)}; split them first"
            else:
                steps_value = next(iter(steps))
                x = [[1.0, r["cells"]] for r in c_rows]
                y = [r["cycles"] - k0_cycles for r in c_rows]
                coef, pred, residual, rank = ols_multi(x, y)
                rel = [abs(p - (r["cycles"] - k0_cycles)) / (r["cycles"] - k0_cycles) if r["cycles"] != k0_cycles else 0.0 for p, r in zip(pred, c_rows)]
                max_cells = max(r["cells"] for r in c_rows)
                key_rows = [r for r in c_rows if r["cells"] >= 0.95 * max_cells]
                key_rel = [
                    abs((coef[0] + coef[1] * r["cells"]) - (r["cycles"] - k0_cycles)) / (r["cycles"] - k0_cycles)
                    for r in key_rows
                    if r["cycles"] != k0_cycles
                ]
                # C-2 (mirror of a5_calibrate.py): leave-one-out holdout, because key_rel is
                # computed on rows the fit already used.
                loo_rel = []
                for r in key_rows:
                    pool = [q for q in c_rows if q is not r]
                    if len(pool) < 3:
                        continue
                    c1f, *_ = ols_multi(
                        [[1.0, q["cells"]] for q in pool],
                        [q["cycles"] - k0_cycles for q in pool],
                    )
                    denom = r["cycles"] - k0_cycles
                    if denom:
                        loo_rel.append(abs(float(c1f[0] + c1f[1] * r["cells"]) - denom) / abs(denom))
                loo_max = max(loo_rel) if loo_rel else None
                # V2 §5.2: the frozen control interval is r in [0.975, 0.980], i.e. per-step
                # occupied input cells in [0.975*N, 0.980*N] (C uses c1*N*s with s = r*T).
                ctrl_lo = FROZEN_CONTROL_INTERVAL[0] * dims["N"]
                ctrl_hi = FROZEN_CONTROL_INTERVAL[1] * dims["N"]
                ctrl_rows = [r for r in c_rows if ctrl_lo <= r["cells"] <= ctrl_hi]
                entry["c_fit"] = {
                    "steps": steps_value,
                    "levels": sorted({r["cells"] for r in c_rows}),
                    "intercept_cycles": float(coef[0]),
                    "slope_cycles_per_cell": float(coef[1]),
                    "c1_cycles_per_input_cell_step": float(coef[1]),
                    "c1_over_H": float(coef[1]) / dims["H"],
                    "c0_plus_R_over_T": float(coef[0]) / steps_value,
                    "rank": rank,
                    "residual_std_cycles": float(np.std(residual, ddof=2)) if len(c_rows) > 2 else None,
                    "max_abs_rel_error": max(rel) if rel else None,
                    "key_interval": {
                        "definition": "cells >= 95% of max measured cells",
                        "scope": "in_sample",
                        "scope_note": (
                            "key 误差在参与拟合的点上计算；外推能力以 LOO 为准（见 CORRECTIONS_2026-11-26.md C-2）。"
                        ),
                        "points": len(key_rows),
                        "max_abs_rel_error": max(key_rel) if key_rel else None,
                        "pass_20pct": bool(key_rel and max(key_rel) < 0.20),
                        "out_of_sample_loo_points": len(loo_rel),
                        "out_of_sample_loo_max_abs_rel_error": loo_max,
                        "pass_20pct_out_of_sample": bool(loo_max is not None and loo_max < 0.20),
                        "frozen_control_cells": [ctrl_lo, ctrl_hi],
                        "frozen_control_rows": len(ctrl_rows),
                        "frozen_control_covered": bool(ctrl_rows),
                        "claim_allowed": bool(
                            key_rel
                            and max(key_rel) < 0.20
                            and loo_max is not None
                            and loo_max < 0.20
                            and bool(ctrl_rows)
                        ),
                    },
                }
                if len(entry["c_fit"]["levels"]) < 3:
                    result["gate_reasons"].append(f"{dataset}: fewer than 3 C cell levels")
                if entry["c_fit"]["key_interval"]["max_abs_rel_error"] is None or not entry["c_fit"]["key_interval"]["pass_20pct"]:
                    result["gate_reasons"].append(f"{dataset}: key-interval relative error not under 20%")
                if not entry["c_fit"]["key_interval"]["pass_20pct_out_of_sample"]:
                    result["gate_reasons"].append(f"{dataset}: key-interval leave-one-out error not under 20%")
                if not entry["c_fit"]["key_interval"]["frozen_control_covered"]:
                    result["gate_reasons"].append(
                        f"{dataset}: no C microkernel level inside the V2 section 5.2 control cells window"
                    )
        else:
            result["gate_reasons"].append(f"{dataset}: no C microkernel rows")
        if b_rows:
            b_points.append((dataset, m_syn, dims["H"], entry["b_median_cycles"], steps_value if c_rows else None))
        if a_rows:
            a_points.append((dataset, m_syn, entry["a_median_cycles"]))
        result["datasets"][dataset] = entry

    if b_points:
        steps_values = {p[4] for p in b_points if p[4]}
        steps_value = min(steps_values) if steps_values else 25
        use_r = len(b_points) >= 3 and len({p[1] for p in b_points}) >= 2
        x = [[steps_value * p[1], steps_value * p[2], 1.0] if use_r else [steps_value * p[1], steps_value * p[2]] for p in b_points]
        y = [p[3] for p in b_points]
        coef, pred, residual, rank = ols_multi(x, y)
        records = []
        for (dataset, _, _, b_cycles, _), p in zip(b_points, pred):
            records.append(
                {
                    "dataset": dataset,
                    "measured_cycles": b_cycles,
                    "predicted_cycles": float(p),
                    "abs_error_cycles": float(abs(p - b_cycles)),
                    "rel_error": float(abs(p - b_cycles) / b_cycles),
                }
            )
        result["dense_fit"] = {
            "fit_form": "B = T*a*M + T*b*H + R" if use_r else "B = T*a*M + T*b*H (R fixed to 0)",
            "a_cycles_per_synapse_step": float(coef[0]),
            "b_cycles_per_hidden_step": float(coef[1]),
            "R_cycles": float(coef[2]) if use_r else 0.0,
            "rank": rank,
            "degrees_of_freedom": len(b_points) - len(coef),
            "records": records,
        }
        if len({p[0] for p in b_points}) < 2:
            result["gate_reasons"].append("B fit uses fewer than 2 datasets; a and b are not independently identified")
    else:
        result["gate_reasons"].append("no B_dense rows")

    if len(a_points) >= 2:
        x = [[p[1], 1.0] for p in a_points]
        y = [p[2] for p in a_points]
        coef, pred, residual, rank = ols_multi(x, y)
        slopes = [p[2] / p[1] for p in a_points]
        result["ann_fit"] = {
            "aA_cycles_per_synapse": float(coef[0]),
            "cA_cycles": float(coef[1]),
            "cA_status": (
                "UNIDENTIFIABLE_NEGATIVE_WITHIN_RESIDUAL"
                if coef[1] < 0
                else "POSITIVE_WITHIN_RESIDUAL"
            ),
            "single_dataset_slopes": {
                p[0]: p[2] / p[1] for p in a_points
            },
            "slope_range_cycles_per_synapse": [min(slopes), max(slopes)],
            "records": [
                {
                    "dataset": p[0],
                    "measured_cycles": p[2],
                    "predicted_cycles": float(q),
                    "rel_error": float(abs(q - p[2]) / p[2]),
                }
                for p, q in zip(a_points, pred)
            ],
            "degrees_of_freedom": len(a_points) - 2,
        }
    else:
        result["ann_fit"] = {"status": "INSUFFICIENT_ANN_POINTS", "points": len(a_points)}
        result["gate_reasons"].append("fewer than 2 ANN dataset points")

    result["gate_candidate"] = len(result["gate_reasons"]) == 0
    return result


def analyze(rows):
    grouped = group(rows)
    platforms = {p: fit_platform(p, ds) for p, ds in grouped.items()}
    overall = all(v["gate_candidate"] for v in platforms.values())
    return {
        "audit_id": "CIE6053-TIER2-A5-MICROKERNEL-FIT",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "MICROKERNEL_FIT_COMPUTED" if overall else "MICROKERNEL_FIT_INCOMPLETE",
        "gate_status": "PENDING_REVIEW" if overall else "PENDING_CALIBRATION",
        "note": "A gate_candidate of true means the supplied data meet the numerical checks; independent review and authorization evidence are still required.",
        "platforms": platforms,
    }


def self_test():
    rng = np.random.default_rng(42)
    rows = []
    truth = {
        "stm32": {"a": 10.5, "b": -150.0, "R": 0.0, "c1": 1300.0, "alpha": 1_000_000.0, "aA": 2.8, "cA": 8000.0},
        "esp32": {"a": 17.0, "b": -300.0, "R": 0.0, "c1": 1800.0, "alpha": 1_400_000.0, "aA": 3.0, "cA": 9000.0},
    }
    clock = {"stm32": 168_000_000, "esp32": 240_000_000}
    for platform, t in truth.items():
        for dataset, dims in DIMS.items():
            m_syn = dims["N"] * dims["H"] + dims["H"] * dims["O"]
            base = {
                "platform": platform,
                "dataset": dataset,
                "clock_hz": clock[platform],
                "order": "C_first",
                "weights_sha256": "0" * 64,
                "kernel_sha256": "0" * 64,
                "output_fnv1a": "0",
            }
            for rnd in range(1, 7):
                rows.append({**base, "kernel": "K0_empty", "round": rnd, "cells": 0, "steps": 25, "cycles": 100.0 + rng.normal(0, 0.5)})
                for cells in (0, 1, 2, 4, 8, 16, 32, int(round(0.9775 * dims["N"]))):
                    cycles = 100.0 + t["alpha"] + t["c1"] * cells + rng.normal(0, 500)
                    rows.append({**base, "kernel": "C_zero" if cells == 0 else "C_cells", "round": rnd, "cells": cells, "steps": 25, "cycles": cycles})
                b_cycles = 100.0 + 25 * (t["a"] * m_syn + t["b"] * dims["H"]) + rng.normal(0, 1000)
                rows.append({**base, "kernel": "B_dense", "round": rnd, "cells": 0, "steps": 25, "cycles": b_cycles})
                a_cycles = t["aA"] * m_syn + t["cA"] + rng.normal(0, 100)
                rows.append({**base, "kernel": "A_ann", "round": rnd, "cells": 0, "steps": 25, "cycles": a_cycles})
    report = analyze(rows)
    failures = []
    for platform, t in truth.items():
        p = report["platforms"][platform]
        for dataset, entry in p["datasets"].items():
            c1 = entry["c_fit"]["c1_cycles_per_input_cell_step"]
            if abs(c1 - t["c1"]) / t["c1"] > 0.01:
                failures.append(f"{platform}/{dataset} c1 {c1:.2f} vs {t['c1']}")
        a = p["dense_fit"]["a_cycles_per_synapse_step"]
        if abs(a - t["a"]) / t["a"] > 0.01:
            failures.append(f"{platform} a {a:.3f} vs {t['a']}")
        aA = p["ann_fit"]["aA_cycles_per_synapse"]
        if abs(aA - t["aA"]) / t["aA"] > 0.01:
            failures.append(f"{platform} aA {aA:.3f} vs {t['aA']}")
    if failures:
        print("SELF-TEST FAIL")
        for item in failures:
            print(" ", item)
        raise SystemExit(1)
    # New gates (CORRECTIONS_2026-11-26.md C-2): the synthetic run must satisfy them...
    for platform, p in report["platforms"].items():
        for dataset, entry in p["datasets"].items():
            ki = entry["c_fit"]["key_interval"]
            if not ki["frozen_control_covered"] or not ki["pass_20pct_out_of_sample"] or not ki["claim_allowed"]:
                print("SELF-TEST FAIL")
                print(f"  {platform}/{dataset} synthetic key gate not satisfied: {ki}")
                raise SystemExit(1)
    # ...and dropping the control-window level must trip the control-coverage gate.
    stripped = [
        r
        for r in rows
        if not (r["kernel"] == "C_cells" and r["cells"] >= int(round(FROZEN_CONTROL_INTERVAL[0] * DIMS[r["dataset"]]["N"])))
    ]
    neg = analyze(stripped)
    if not any(
        "control cells window" in reason
        for p in neg["platforms"].values()
        for reason in p["gate_reasons"]
    ):
        print("SELF-TEST FAIL")
        print("  removing the control-window level did not trip the V2 5.2 coverage gate")
        raise SystemExit(1)
    print("SELF-TEST PASS")
    print(f"platforms={sorted(report['platforms'])} gate_candidate={report['gate_status']}")
    print("recovered constants match synthetic truth within 1%; control-window coverage gate trips when the level is removed; no files written, no board access")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", help="microkernel CSV path")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out-prefix", default="a5_microkernel_fit")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.csv:
        parser.error("--csv is required unless --self-test is used")
    guard_paths(OUT_DIR, [f"{args.out_prefix}.json"])
    rows = read_rows(args.csv)
    if not rows:
        raise SystemExit("CSV has no data rows")
    report = analyze(rows)
    out_json = OUT_DIR / f"{args.out_prefix}.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_json.relative_to(ROOT)}")
    print(f"status={report['status']} gate={report['gate_status']}")


if __name__ == "__main__":
    main()