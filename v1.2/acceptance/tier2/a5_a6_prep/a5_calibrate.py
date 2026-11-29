#!/usr/bin/env python3
"""A5 calibration preparation: model fit against frozen board logs.

This is a post-hoc fit of already-existing dense/sparse/ANN cycle logs. It is NOT
the A5 microkernel calibration required by V2 section 4.4, does not create new
measurements, and does not pass the A5 gate. It validates the fit pipeline,
reports provisional constants and residuals, and documents where the simple
linear C(s) model fails on the existing whole-kernel data.
"""
import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_guard import guard_paths as _guard_paths
if __name__ == "__main__":
    _guard_paths(Path(__file__).resolve().parent, ['a5_provisional_calibration.json', 'a5_provisional_calibration.md'])


ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
OUT_JSON = OUT_DIR / "a5_provisional_calibration.json"
OUT_MD = OUT_DIR / "a5_provisional_calibration.md"

T = 25
DIMS = {
    "mnist": {"N": 784, "H": 128, "O": 10, "frame_bytes": 98},
    "shd": {"N": 700, "H": 64, "O": 20, "frame_bytes": 88},
    "nmnist": {"N": 2312, "H": 64, "O": 10, "frame_bytes": 289},
}
CLOCK_HZ = {"stm32": 168_000_000, "esp32": 240_000_000}

# Multiple series are kept separate because they come from different builds and
# cover different occupancy regimes. They are not silently concatenated.
# V2 §5.2 冻结对照区间（唯一有效值）与 Phase 1 D-05 判废的历史区间。
# 详见本目录 CORRECTIONS_2026-11-26.md 的 C-1/C-2/C-3。
FROZEN_CONTROL_INTERVAL = (0.975, 0.980)
INVALID_HISTORICAL_INTERVAL = (0.9994898, 0.9995408)
# D-05 的区间按百分比 5 位小数书写（99.94898%），原始 r 值多出末位尾数，
# 因此比较时加 1e-7 容差，否则会漏掉 0.9994897959 / 0.9995408163 这两个端点。
INTERVAL_EPS = 1e-7
CONTROL_SOURCE = (
    "CIE6053_修正版项目书_V2.docx §5.2（冻结对照 [97.5%,98.0%]）"
    " + phase1_acceptance_2026-11-26/discrepancy_log.md D-05"
    "（历史 MNIST [99.94898%,99.95408%] 区间无效）"
)

SERIES = [
    {
        "platform": "stm32",
        "dataset": "mnist",
        "series": "low_density",
        "path": "handoff/artifacts/stm32_ann_density_results/summary.csv",
        "format": "stm32_table",
        "role": "STM32 MNIST A/B/C near-zero density sweep (3 real + 39 synthetic, r<=0.157)",
    },
    {
        "platform": "stm32",
        "dataset": "mnist",
        "series": "high_density",
        "path": "handoff/artifacts/stm32_crossover_results/layouts.csv",
        "format": "stm32_layouts",
        "role": "STM32 MNIST B/C high-density crossover (39 layouts, r=0.75..1.0, no ANN)",
    },
    {
        "platform": "stm32",
        "dataset": "shd",
        "series": "real",
        "path": "handoff/artifacts/stm32_shd_results/summary.csv",
        "format": "stm32_table",
        "role": "STM32 SHD A/B/C 20 frozen real samples, 6 rounds",
    },
    {
        "platform": "stm32",
        "dataset": "nmnist",
        "series": "real",
        "path": "handoff/artifacts/stm32_nmnist_results/summary.csv",
        "format": "stm32_table",
        "role": "STM32 N-MNIST A/B/C 20 frozen real samples, 6 rounds",
    },
    {
        "platform": "esp32",
        "dataset": "mnist",
        "series": "full_range",
        "path": "esp32/esp32_snn/results/cross_platform_samples.csv",
        "format": "esp32_table",
        "role": "ESP32-S3 MNIST B/C sweep (16 real + 49 synthetic, r=0..1, no ANN)",
    },
    {
        "platform": "esp32",
        "dataset": "shd",
        "series": "real",
        "path": "esp32_events/projects/shd/results/samples.csv",
        "format": "esp32_table",
        "role": "ESP32-S3 SHD B/C 20 frozen real samples, 6 rounds, no ANN",
    },
    {
        "platform": "esp32",
        "dataset": "nmnist",
        "series": "real",
        "path": "esp32_events/projects/nmnist/results/samples.csv",
        "format": "esp32_table",
        "role": "ESP32-S3 N-MNIST B/C 20 frozen real samples, 6 rounds, no ANN",
    },
]

# 序列取证状态：只有 stm32/mnist/high_density 的测量段整体落在 Phase 1 D-05 判废的
# 历史区间内，因此它的“实测括号”不得作为当前对照结论（CORRECTIONS_2026-11-26.md C-1）。
PROVENANCE_STATUS = {
    ("stm32", "mnist", "high_density"): (
        "SUPERSEDED_BY_PHASE1_D05",
        "该序列 r=0.99949–0.99954 落在 Phase 1 D-05 判废的历史 MNIST 对照区间内；"
        "V2 §5.2 有效冻结对照区间为 [0.975,0.980]。数据保留作审计证据，"
        "但其断点括号不得作为当前结论，也不得驱动 primary_series。",
    ),
}
DEFAULT_PROVENANCE = (
    "VALID_FROZEN_LOG",
    "既有冻结日志：未被 Phase 1 D-05 判废；用于事后拟合，但不等于 V2 §5.2 冻结对照点实测。",
)


def provenance_of(spec):
    return PROVENANCE_STATUS.get(
        (spec["platform"], spec["dataset"], spec["series"]), DEFAULT_PROVENANCE
    )


def control_coverage(rs):
    """对照 V2 §5.2 有效区间与 D-05 判废区间的实测覆盖情况。"""
    lo, hi = FROZEN_CONTROL_INTERVAL
    inv_lo, inv_hi = INVALID_HISTORICAL_INTERVAL
    in_control = [r for r in rs if lo - INTERVAL_EPS <= r <= hi + INTERVAL_EPS]
    in_invalid = [r for r in rs if inv_lo - INTERVAL_EPS <= r <= inv_hi + INTERVAL_EPS]
    return {
        "frozen_control_interval": [lo, hi],
        "control_source": CONTROL_SOURCE,
        "measurements_in_control_interval": len(in_control),
        "measurements_in_invalidated_interval": len(in_invalid),
        "control_interval_covered_by_measurements": bool(in_control),
        "control_interval_straddled_by_grid": bool(
            any(r < lo for r in rs) and any(r > hi for r in rs)
        ),
    }


REQUIRED_MODEL = (
    "B = T*(a*M + b*H) + R; "
    "C = T*c0 + c1*N*s + R; "
    "A = aA*MA + cA; "
    "M = MA = N*H + H*O; s = r*T"
)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def pick(row, names):
    for name in names:
        if name in row and row[name] not in ("", None):
            return float(row[name])
    return None


def load_points(spec):
    with (ROOT / spec["path"]).open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    points = []
    for row in rows:
        if spec["format"] == "stm32_table":
            r = float(row["input_spike_rate"])
            b = pick(row, ("dense_cycles_median", "dense_median_cycles"))
            c = pick(row, ("sparse_cycles_median", "sparse_median_cycles"))
            a = pick(row, ("ann_cycles_median", "ann_median_cycles"))
        elif spec["format"] == "stm32_layouts":
            r = float(row["input_rate"])
            b = pick(row, ("dense_median_cycles",))
            c = pick(row, ("sparse_median_cycles",))
            a = None
        else:  # esp32_table
            r = float(row["input_spike_rate"])
            b = pick(row, ("esp32_dense_median_cycles", "dense_median_cycles"))
            c = pick(row, ("esp32_sparse_median_cycles", "sparse_median_cycles"))
            # The ESP32 tables include STM32 ANN columns; never treat them as ESP32 ANN.
            a = None
        if b is None or c is None:
            continue
        points.append(
            {
                "case": row.get("case") or row.get("name"),
                "r": r,
                "s": r * T,
                "B": b,
                "C": c,
                "A": a,
            }
        )
    return points


def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return None
    return vals[n // 2] if n % 2 else 0.5 * (vals[n // 2 - 1] + vals[n // 2])


def percentile(values, q):
    vals = sorted(values)
    if not vals:
        return None
    pos = (len(vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def ols(xs, ys):
    n = len(xs)
    xbar = sum(xs) / n
    ybar = sum(ys) / n
    sxx = sum((x - xbar) ** 2 for x in xs)
    sxy = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = ybar - slope * xbar
    preds = [intercept + slope * x for x in xs]
    residuals = [y - p for y, p in zip(ys, preds)]
    ss_res = sum(e * e for e in residuals)
    ss_tot = sum((y - ybar) ** 2 for y in ys)
    r2 = 1.0 - ss_res / ss_tot if ss_tot else None
    sigma2 = ss_res / (n - 2) if n > 2 else None
    se_slope = math.sqrt(sigma2 / sxx) if sigma2 is not None else None
    se_intercept = (
        math.sqrt(sigma2 * (1.0 / n + xbar * xbar / sxx)) if sigma2 is not None else None
    )
    cov = -xbar * sigma2 / sxx if sigma2 is not None else None
    return {
        "n": n,
        "slope": slope,
        "intercept": intercept,
        "r2": r2,
        "residual_std": math.sqrt(sigma2) if sigma2 is not None else None,
        "se_slope": se_slope,
        "se_intercept": se_intercept,
        "cov_slope_intercept": cov,
        "xbar": xbar,
        "predictions": preds,
        "residuals": residuals,
    }


def rel_errors(measured, predicted):
    return [abs(p - m) / abs(m) if m else None for m, p in zip(measured, predicted)]


def linear_solve3(a, b):
    m = [list(row) + [rhs] for row, rhs in zip(a, b)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        div = m[col][col]
        m[col] = [v / div for v in m[col]]
        for r in range(3):
            if r != col:
                factor = m[r][col]
                m[r] = [v - factor * w for v, w in zip(m[r], m[col])]
    return [m[i][3] for i in range(3)]


def analyze_series(spec, points):
    dims = DIMS[spec["dataset"]]
    b_med = median([p["B"] for p in points])
    a_vals = [p["A"] for p in points if p["A"] is not None]
    a_med = median(a_vals) if a_vals else None
    fit_all = ols([p["s"] for p in points], [p["C"] for p in points])
    high_points = [p for p in points if p["r"] >= 0.5]
    fit_high = ols([p["s"] for p in high_points], [p["C"] for p in high_points]) if len(high_points) >= 8 else None
    chosen_name = "high_density_segment" if fit_high else "all_points"
    fit = fit_high or fit_all
    fit_src = high_points if fit_high else points
    status, status_note = provenance_of(spec)
    ctrl = control_coverage([p["r"] for p in points])
    rel = rel_errors([p["C"] for p in points], fit_all["predictions"])
    max_r = max(p["r"] for p in points)
    if max_r >= 0.95:
        key_lo, key_hi = 0.95, max_r
        key_def = "r in [0.95, max observed r]"
    else:
        key_lo = percentile([p["r"] for p in points], 0.75)
        key_hi = max_r
        key_def = "r in [p75, max observed r] (no measurements at r>=0.95)"
    key_points = [p for p in points if key_lo <= p["r"] <= key_hi]
    key_errors = [
        abs((fit["intercept"] + fit["slope"] * p["s"]) - p["C"]) / p["C"] for p in key_points
    ]
    key_max = max(key_errors) if key_errors else None
    # C-2: leave-one-out holdout over the same key points. The in-sample number above is
    # computed on points the fit already saw, so it cannot show predictive power.
    loo_errors = []
    for p in key_points:
        pool = [q for q in fit_src if q is not p]
        if len(pool) < 3:
            continue
        f1 = ols([q["s"] for q in pool], [q["C"] for q in pool])
        loo_errors.append(abs(f1["intercept"] + f1["slope"] * p["s"] - p["C"]) / p["C"])
    loo_max = max(loo_errors) if loo_errors else None
    s_star = (b_med - fit["intercept"]) / fit["slope"] if fit["slope"] else None
    se_s_star = None
    if s_star is not None and fit["se_intercept"] is not None and fit["se_slope"] is not None:
        var = (
            fit["se_intercept"] ** 2
            + (s_star**2) * (fit["se_slope"] ** 2)
            + 2 * s_star * fit["cov_slope_intercept"]
        ) / (fit["slope"] ** 2)
        se_s_star = math.sqrt(max(var, 0.0))
    below = [p for p in points if p["C"] < p["B"]]
    above = [p for p in points if p["C"] >= p["B"]]
    bracket = None
    if below and above:
        last_below = max(below, key=lambda p: p["r"])
        first_above = min(above, key=lambda p: p["r"])
        if last_below["r"] <= first_above["r"]:
            bracket = {
                "lower_r": last_below["r"],
                "lower_C_over_B": last_below["C"] / last_below["B"],
                "upper_r": first_above["r"],
                "upper_C_over_B": first_above["C"] / first_above["B"],
            }
    # C-1: a bracket only means something if it is not inside the D-05 invalidated region
    # and if it actually straddles the V2 §5.2 frozen control interval.
    bracket_usable = False
    if bracket:
        inv_lo, inv_hi = INVALID_HISTORICAL_INTERVAL
        inside_invalid = bool(
            inv_lo - INTERVAL_EPS <= bracket["lower_r"] and bracket["upper_r"] <= inv_hi + INTERVAL_EPS
        )
        spans_control = bool(
            bracket["lower_r"] <= FROZEN_CONTROL_INTERVAL[0] + INTERVAL_EPS
            and bracket["upper_r"] >= FROZEN_CONTROL_INTERVAL[1] - INTERVAL_EPS
        )
        bracket["inside_invalidated_interval"] = inside_invalid
        bracket["spans_frozen_control_interval"] = spans_control
        bracket["validity"] = (
            "SUPERSEDED_BY_PHASE1_D05"
            if (inside_invalid or status == "SUPERSEDED_BY_PHASE1_D05")
            else "SERIES_LOCAL_MEASUREMENT"
        )
        bracket_usable = bool(bracket["validity"] == "SERIES_LOCAL_MEASUREMENT" and spans_control)
        bracket["usable_for_conclusion"] = bracket_usable
        bracket["note"] = (
            "C/B 在该 r 区间内跨越 1.0，是实测括号；结论范围仅限该构建/该序列，"
            "且必须覆盖 V2 §5.2 冻结对照区间才可作为对照证据。"
        )
    c1 = fit["slope"] / dims["N"]
    return {
        "platform": spec["platform"],
        "dataset": spec["dataset"],
        "series": spec["series"],
        "role": spec["role"],
        "points": len(points),
        "r_min": min(p["r"] for p in points),
        "r_max": max_r,
        "s_min": min(p["s"] for p in points),
        "s_max": max(p["s"] for p in points),
        "B_median_cycles": b_med,
        "A_median_cycles": a_med,
        "fit_all_points": {
            "intercept_cycles": fit_all["intercept"],
            "slope_cycles_per_s": fit_all["slope"],
            "r2": fit_all["r2"],
            "max_abs_rel_error": max(e for e in rel if e is not None),
            "mean_abs_rel_error": sum(e for e in rel if e is not None) / len(points),
        },
        "fit_high_segment": (
            {
                "intercept_cycles": fit_high["intercept"],
                "slope_cycles_per_s": fit_high["slope"],
                "r2": fit_high["r2"],
                "n": fit_high["n"],
            }
            if fit_high
            else None
        ),
        "chosen_fit": chosen_name,
        "C_fit": {
            "intercept_cycles": fit["intercept"],
            "slope_cycles_per_s": fit["slope"],
            "r2": fit["r2"],
            "residual_std_cycles": fit["residual_std"],
            "se_slope": fit["se_slope"],
            "se_intercept": fit["se_intercept"],
            "c1_cycles_per_input_cell_step": c1,
            "c1_over_H_cycles_per_synapse_cell_step": c1 / dims["H"],
            "c0_plus_R_over_T_cycles": fit["intercept"] / T,
        },
        "crossing_model": {
            "s_star": s_star,
            "r_star": s_star / T if s_star is not None else None,
            "se_s_star": se_s_star,
            "extrapolated_beyond_observed_r": bool(s_star is not None and s_star / T > max_r * 1.02),
            # C-3: r* is only a claim when it sits inside measured r and the measured
            # bracket is usable; otherwise the breakpoint is unresolved pending A3.
            "breakpoint_status": (
                "NOT_RESOLVED_REQUIRES_A3_GRID"
                if (
                    s_star is None
                    or (s_star is not None and s_star / T > max_r * 1.02)
                    or not bracket_usable
                )
                else "BRACKETED_BY_MEASUREMENTS"
            ),
            "r_star_usable_for_conclusion": bool(
                bracket_usable and s_star is not None and s_star / T <= max_r * 1.02
            ),
        },
        "observed_crossing_bracket": bracket,
        "frozen_control": ctrl,
        "provenance_status": status,
        "provenance_note": status_note,
        "key_interval": {
            "definition": key_def,
            "scope": "in_sample",
            "scope_note": (
                "误差在参与该拟合的点上评估，只说明分段线性形式与自身数据一致，"
                "不构成预测能力，也不构成 V2 §5.2 对照结论。"
            ),
            "points": len(key_points),
            "max_abs_rel_error": key_max,
            "out_of_sample_loo_points": len(loo_errors),
            "out_of_sample_loo_max_abs_rel_error": loo_max,
            "threshold": 0.20,
            "pass_20pct": (key_max is not None and key_max < 0.20),
            "pass_20pct_out_of_sample": (loo_max is not None and loo_max < 0.20),
            "frozen_control_directly_measured": bool(ctrl["measurements_in_control_interval"] > 0),
            "frozen_control_bounded_by_bracket": bracket_usable,
            "claim_allowed": bool(
                (key_max is not None and key_max < 0.20)
                and (loo_max is not None and loo_max < 0.20)
                and (
                    ctrl["measurements_in_control_interval"] > 0
                    or bracket_usable
                )
                and status != "SUPERSEDED_BY_PHASE1_D05"
            ),
        },
    }


def choose_primary(series_results):
    # Prefer the series whose observed/model crossing is inside its measured r range
    # and which reaches the highest occupancy. C-1: a bracket that is superseded by
    # Phase 1 D-05, or that misses the V2 §5.2 control interval, must not win here.
    def score(rec):
        bracket = rec["observed_crossing_bracket"]
        bracket_in = bool(bracket and bracket.get("usable_for_conclusion"))
        return (bracket_in, rec["r_max"], rec["points"])

    usable = [rec for rec in series_results if rec["provenance_status"] != "SUPERSEDED_BY_PHASE1_D05"]
    pool = usable or series_results
    return sorted(pool, key=score, reverse=True)[0]


def fit_dense(primary_by_dataset, platform):
    records = []
    for dataset, rec in primary_by_dataset.items():
        dims = DIMS[dataset]
        m_syn = dims["N"] * dims["H"] + dims["H"] * dims["O"]
        records.append(
            {
                "dataset": dataset,
                "series_used": rec["series"],
                "M": m_syn,
                "H": dims["H"],
                "B": rec["B_median_cycles"],
                "T_M": T * m_syn,
                "T_H": T * dims["H"],
            }
        )
    xs = [[r["T_M"], r["T_H"]] for r in records]
    ys = [r["B"] for r in records]
    s11 = sum(x[0] * x[0] for x in xs)
    s12 = sum(x[0] * x[1] for x in xs)
    s22 = sum(x[1] * x[1] for x in xs)
    t1 = sum(x[0] * y for x, y in zip(xs, ys))
    t2 = sum(x[1] * y for x, y in zip(xs, ys))
    det = s11 * s22 - s12 * s12
    a = (t1 * s22 - t2 * s12) / det
    b = (t2 * s11 - t1 * s12) / det
    for r in records:
        r["predicted_R0"] = a * r["T_M"] + b * r["T_H"]
        r["rel_error_R0"] = abs(r["predicted_R0"] - r["B"]) / r["B"]
    exact = linear_solve3(
        [[r["T_M"], r["T_H"], 1.0] for r in records],
        [r["B"] for r in records],
    )
    for r in records:
        if exact:
            r["predicted_with_R"] = exact[0] * r["T_M"] + exact[1] * r["T_H"] + exact[2]
            r["rel_error_with_R"] = abs(r["predicted_with_R"] - r["B"]) / r["B"]
    return {
        "platform": platform,
        "fit_R0": {"a_cycles_per_synapse_step": a, "b_cycles_per_hidden_step": b, "R": 0.0},
        "fit_exact_with_R": (
            {"a": exact[0], "b": exact[1], "R": exact[2], "degrees_of_freedom": 0}
            if exact
            else None
        ),
        "records": records,
        "note": "With three datasets the 3-parameter model has 0 residual degrees of freedom; only the R=0 two-parameter fit has 1.",
    }


def fit_ann(groups, platform):
    records = []
    for (plat, dataset), recs in groups.items():
        if plat != platform:
            continue
        a_vals = [rec["A_median_cycles"] for rec in recs if rec["A_median_cycles"] is not None]
        if not a_vals:
            continue
        dims = DIMS[dataset]
        m_syn = dims["N"] * dims["H"] + dims["H"] * dims["O"]
        records.append({"dataset": dataset, "M": m_syn, "A": median(a_vals)})
    if len(records) < 2:
        return {
            "platform": platform,
            "status": "NO_USABLE_ANN_MEASUREMENT",
            "records": records,
            "note": "No ANN cycles exist for this platform; A/C constants cannot be fitted.",
        }
    xs = [r["M"] for r in records]
    ys = [r["A"] for r in records]
    fit = ols(xs, ys)
    for r in records:
        r["predicted"] = fit["intercept"] + fit["slope"] * r["M"]
        r["rel_error"] = abs(r["predicted"] - r["A"]) / r["A"]
    return {
        "platform": platform,
        "status": "PROVISIONAL_TWO_PARAMETER_FIT",
        "aA_cycles_per_synapse": fit["slope"],
        "cA_cycles": fit["intercept"],
        "records": records,
        "degrees_of_freedom": len(records) - 2,
        "note": "ANN cycles are constant within a dataset; three dataset points leave one residual degree of freedom.",
    }


BOARD_RUN = ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26"


def load_board_ann_points():
    """Read the 2026-11-26 ESP32 board ANN medians at T=25 (read-only)."""
    points = {}
    provenance = {}
    for dataset in ("mnist", "shd", "nmnist"):
        path = BOARD_RUN / f"{dataset}_selftest_6rounds.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        count = 16 if dataset == "mnist" else 20
        values = [
            data["per_vector"][f"{dataset}-{i:02d}-T25"]["median"] for i in range(count)
        ]
        dims = DIMS[dataset]
        m_syn = dims["N"] * dims["H"] + dims["H"] * dims["O"]
        points[dataset] = {
            "dataset": dataset,
            "M": m_syn,
            "A": median(values),
            "samples": count,
            "rounds": data["rounds"],
            "selftest_status": data["status"],
            "per_sample_slopes": [value / m_syn for value in values],
        }
        provenance[f"board.{dataset}.ann"] = {
            "path": str(path.relative_to(ROOT)),
            "role": f"ESP32-S3 board ANN six-round median cycles, {count} T=25 real samples",
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "points": count,
        }
    return points, provenance


def fit_board_ann(points):
    """Fit ESP32 ANN from three dataset medians; keep cA identifiability explicit."""
    records = [points[dataset] for dataset in ("mnist", "shd", "nmnist")]
    xs = [r["M"] for r in records]
    ys = [r["A"] for r in records]
    fit = ols(xs, ys)
    for r in records:
        r["slope_cycles_per_synapse"] = r["A"] / r["M"]
        r["predicted"] = fit["intercept"] + fit["slope"] * r["M"]
        r["rel_error"] = abs(r["predicted"] - r["A"]) / r["A"]
    slope_zero = sum(a * m for a, m in zip(ys, xs)) / sum(m * m for m in xs)
    pred_zero = [slope_zero * m for m in xs]
    rel_zero = [abs(p - y) / y for p, y in zip(pred_zero, ys)]
    cA = fit["intercept"]
    return {
        "platform": "esp32",
        "status": "BOARD_MEASURED_PROVISIONAL_TWO_PARAMETER_FIT",
        "source": "board_runs_2026-11-26 six-round ANN self-test; T=25 real samples",
        "aA_cycles_per_synapse": fit["slope"],
        "cA_cycles": cA,
        "cA_status": (
            "UNIDENTIFIABLE_NEGATIVE_WITHIN_RESIDUAL"
            if cA < 0
            else "POSITIVE_WITHIN_RESIDUAL"
        ),
        "cA_zero_constrained_slope_cycles_per_synapse": slope_zero,
        "cA_zero_constrained_max_abs_rel_error": max(rel_zero),
        "single_dataset_slopes": {
            r["dataset"]: r["slope_cycles_per_synapse"] for r in records
        },
        "slope_range_cycles_per_synapse": [
            min(r["slope_cycles_per_synapse"] for r in records),
            max(r["slope_cycles_per_synapse"] for r in records),
        ],
        "max_abs_rel_error": max(r["rel_error"] for r in records),
        "records": records,
        "degrees_of_freedom": len(records) - 2,
        "note": (
            "Three dataset points leave one degree of freedom. A negative cA is a residual "
            "offset, not a physical constant; quote the single-dataset slope range or the "
            "cA=0 constrained slope instead."
        ),
    }


def main():
    series_results = []
    provenance = {}
    groups = {}
    for spec in SERIES:
        points = load_points(spec)
        rec = analyze_series(spec, points)
        rec["_points"] = points
        series_results.append(rec)
        key = (spec["platform"], spec["dataset"])
        groups.setdefault(key, []).append(rec)
        provenance[f"{spec['platform']}.{spec['dataset']}.{spec['series']}"] = {
            "path": spec["path"],
            "role": spec["role"],
            "provenance_status": rec["provenance_status"],
            "provenance_note": rec["provenance_note"],
            "bytes": (ROOT / spec["path"]).stat().st_size,
            "sha256": sha256(ROOT / spec["path"]),
            "points": len(points),
        }
    primary_by_platform = {}
    for (platform, dataset), recs in groups.items():
        primary = choose_primary(recs)
        primary_by_platform.setdefault(platform, {})[dataset] = primary
    for rec in series_results:
        rec.pop("_points", None)
    dense_fits = {p: fit_dense(recs, p) for p, recs in primary_by_platform.items()}
    ann_log_fits = {p: fit_ann(groups, p) for p in ("stm32", "esp32")}
    board_points, board_provenance = load_board_ann_points()
    board_ann_fit = fit_board_ann(board_points)
    provenance.update(board_provenance)
    ann_fits = {"stm32": ann_log_fits["stm32"], "esp32": board_ann_fit}
    key_checks = [
        {
            "platform": rec["platform"],
            "dataset": rec["dataset"],
            "series": rec["series"],
            "chosen_fit": rec["chosen_fit"],
            "provenance_status": rec["provenance_status"],
            "breakpoint_status": rec["crossing_model"]["breakpoint_status"],
            "measurements_in_control_interval": rec["frozen_control"]["measurements_in_control_interval"],
            "measurements_in_invalidated_interval": rec["frozen_control"]["measurements_in_invalidated_interval"],
            **rec["key_interval"],
        }
        for rec in series_results
    ]
    key_pass = all(c["pass_20pct"] for c in key_checks)
    key_claim = all(c["claim_allowed"] for c in key_checks)
    frozen_control_check = {
        "reference": CONTROL_SOURCE,
        "frozen_control_interval": [FROZEN_CONTROL_INTERVAL[0], FROZEN_CONTROL_INTERVAL[1]],
        "measurements_in_frozen_control_interval": sum(
            c["measurements_in_control_interval"] for c in key_checks
        ),
        "measurements_in_invalidated_interval": sum(
            c["measurements_in_invalidated_interval"] for c in key_checks
        ),
        "series_with_usable_bracket_over_control_interval": [
            f"{rec['platform']}/{rec['dataset']}/{rec['series']}"
            for rec in series_results
            if (rec["observed_crossing_bracket"] or {}).get("usable_for_conclusion")
        ],
        "superseded_brackets": [
            f"{rec['platform']}/{rec['dataset']}/{rec['series']}"
            for rec in series_results
            if (rec["observed_crossing_bracket"] or {}).get("validity") == "SUPERSEDED_BY_PHASE1_D05"
        ],
        "conclusion": (
            "没有任何序列在 V2 §5.2 有效冻结对照区间 [0.975,0.980] 内有实测点；"
            "唯一覆盖该区间的实测括号来自 esp32/mnist/full_range（r=0.95–0.99）。"
            "stm32/mnist 的历史括号位于 D-05 判废区间，只能作为审计证据。"
            "因此交叉点结论仍需 A3 统一密度网格补测。"
        ),
    }

    a3_control = None
    a3_path = BOARD_RUN / "A3_CONTROL_REPORT.json"
    if a3_path.exists():
        a3_report = json.loads(a3_path.read_text(encoding="utf-8"))
        esp32_sets = a3_report.get("esp32_datasets") or {"mnist": a3_report["esp32"]}
        usable = [d for d, v in esp32_sets.items() if v["crossing_bracket"].get("crosses_one")]
        a3_control = {
            "source": str(a3_path.relative_to(ROOT)),
            "sha256": sha256(a3_path),
            "status": a3_report["A3_status"],
            "esp32_datasets": esp32_sets,
            "stm32": a3_report["stm32"],
            "checks": a3_report["checks"],
            "crossing_bracket": esp32_sets["mnist"]["crossing_bracket"],
            "datasets_crossing_one": usable,
            "claim_allowed": bool(usable),
        }
        frozen_control_check["measurements_in_frozen_control_interval"] += 6 * len(esp32_sets)
        for dataset_name in usable:
            label = f"esp32/{dataset_name}/a3_control"
            if label not in frozen_control_check["series_with_usable_bracket_over_control_interval"]:
                frozen_control_check["series_with_usable_bracket_over_control_interval"].append(label)
        frozen_control_check["esp32_a3_control"] = a3_control["crossing_bracket"]
        frozen_control_check["conclusion"] = (
            "ESP32 A3 三数据集均在 [0.975,0.980] 内实测 3 布局 × 6 轮；仅 MNIST 的 C/B 跨 1，"
            "SHD/N-MNIST 在两点均未穿 1（报未分辨）。STM32 仍为 0 点且硬件被用户移除。"
        )

    # Concrete evidence that C is not a function of input occupancy alone.
    esp32_mnist = next(r for r in series_results if r["platform"] == "esp32" and r["dataset"] == "mnist")
    esp32_low = [p for p in load_points(next(s for s in SERIES if s["platform"] == "esp32" and s["dataset"] == "mnist")) if p["r"] <= 0.09]
    low_c = [p["C"] for p in esp32_low]
    plateau = {
        "r_range": [min(p["r"] for p in esp32_low), max(p["r"] for p in esp32_low)],
        "C_min": min(low_c),
        "C_max": max(low_c),
        "step_ratio": max(low_c) / min(low_c),
        "note": "ESP32 MNIST sparse cycles jump by more than an order of magnitude at low input occupancy while dense cycles stay constant; C depends on hidden activity, not s alone.",
    }

    micro = None
    micro_path = BOARD_RUN / "A5_MICROKERNEL_ESP32.json"
    if micro_path.exists():
        micro_report = json.loads(micro_path.read_text(encoding="utf-8"))
        micro = {
            "source": str(micro_path.relative_to(ROOT)),
            "sha256": sha256(micro_path),
            "status": micro_report["A5_status"],
            "model_adequate_all_datasets": micro_report["model_adequate_all_datasets"],
            "datasets": {
                d: {
                    "chosen_model": v["chosen_model"],
                    "max_abs_rel_error": v["C_models"][v["chosen_model"]]["max_abs_rel_error"],
                    "loo_max_abs_rel_error": v["C_models"][v["chosen_model"]]["loo_max_abs_rel_error"],
                    "model_adequate": v["model_adequate"],
                    "layout_spread_max_ratio": max(x["ratio"] for x in v["layout_spread_K2"].values()),
                }
                for d, v in micro_report["datasets"].items()
            },
            "dense_fit": micro_report["dense_fit"],
            "ann_fit": micro_report["ann_fit"],
            "stm32_status": micro_report["stm32_status"],
            "limitations": micro_report["limitations"],
        }

    layout_model = None
    layout_path = BOARD_RUN / "A5_LAYOUT_MODEL_ESP32.json"
    if layout_path.exists():
        lm_report = json.loads(layout_path.read_text(encoding="utf-8"))
        layout_model = {
            "source": str(layout_path.relative_to(ROOT)),
            "sha256": sha256(layout_path),
            "model_version": lm_report["model_version"],
            "status": lm_report["status"],
            "best_model": lm_report["best_model"],
            "stability": lm_report["stability"],
            "constraints": lm_report["constraints"],
        }

    micro_stm32 = None
    micro_stm32_path = BOARD_RUN / "A5_MICROKERNEL_STM32.json"
    if micro_stm32_path.exists():
        report = json.loads(micro_stm32_path.read_text(encoding="utf-8"))
        micro_stm32 = {
            "source": str(micro_stm32_path.relative_to(ROOT)),
            "sha256": sha256(micro_stm32_path),
            "status": report["A5_status"],
            "model_adequate_all_datasets": report["model_adequate_all_datasets"],
            "datasets": {
                d: {
                    "chosen_model": v["chosen_model"],
                    "max_abs_rel_error": v["C_models"][v["chosen_model"]]["max_abs_rel_error"],
                    "loo_max_abs_rel_error": v["C_models"][v["chosen_model"]]["loo_max_abs_rel_error"],
                    "model_adequate": v["model_adequate"],
                    "layout_spread_max_ratio": max(x["ratio"] for x in v["layout_spread_K2"].values()),
                }
                for d, v in report["datasets"].items()
            },
            "dense_fit": report["dense_fit"],
            "ann_fit": report["ann_fit"],
            "limitations": report["limitations"],
        }

    result = {
        "audit_id": "CIE6053-TIER2-A5-PROVISIONAL-CALIBRATION-2026-11-26",
        "version": "1.8.0",
        "supersedes": "1.7.0",
        "corrections_applied": [
            "C-1 弃用落在 Phase 1 D-05 判废区间的 stm32/mnist 实测括号，并将其排除出 primary 选择",
            "C-2 key_interval 标注为 in_sample，并补充留一（LOO）外推误差与 claim_allowed 门禁",
            "C-3 外推得到的 r* 一律标 NOT_RESOLVED_REQUIRES_A3_GRID，不再作为断点结论输出",
            "F-2 board_access 限定为本拟合输入范围；项目板端状态另记，不再读成全局无板端访问",
            "F-3 引入 2026-11-26 ESP32 ANN 板端六轮增量；报告 aA 斜率范围并标记负 cA 不可辨识",
            "F-5 增加跨平台运行库与计时边界限制，A/B 比值不作为纯硬件结论",
            "A3 控制点扩展至 ESP32 SHD/N-MNIST：0.975/0.980 ×3 布局×6 轮；两者窗口内不穿 1，按未分辨报告",
            "A5 K0–K5 微内核：ESP32 三数据集各 408 行 × 6 轮完成；线性 C 模型在布局变化下不充分，c1 不可辨识；STM32 硬件被用户移除",
        ],
        "corrections_reference": "acceptance/tier2/a5_a6_prep/CORRECTIONS_2026-11-26.md; acceptance/tier2/a5_a6_prep/AUDIT_FINDINGS_2026-11-26.md",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": (
            "PARTIAL_BOTH_PLATFORMS_MICROKERNEL_MEASURED_MODEL_INADEQUATE"
            if micro and micro_stm32 and not micro.get("model_adequate_all_datasets")
            and not micro_stm32.get("model_adequate_all_datasets")
            else (micro["status"] if micro else "PROVISIONAL_POSTHOC_FIT_OF_FROZEN_AND_BOARD_ANN_LOGS")
        ),
        "posthoc_fit_status": "PROVISIONAL_POSTHOC_FIT_OF_FROZEN_AND_BOARD_ANN_LOGS",
        "microkernel_esp32_status": micro["status"] if micro else None,
        "microkernel_stm32_status": micro_stm32["status"] if micro_stm32 else None,
        "gate_status": "PENDING_CALIBRATION",
        "provisional": True,
        "board_access": "NONE_FOR_THIS_FIT",
        "project_board_access": "AUTHORIZED_FLASH_AND_SERIAL_IN_BOARD_RUN_2026-11-26",
        "board_access_note": "This fit only imports the board ANN JSON read-only; the device work happened in board_runs_2026-11-26.",
        "policy": "No new build, flash, serial, reset, or measurement in this fit; all inputs are hashed below.",
        "model": {
            "equations": REQUIRED_MODEL,
            "T": T,
            "units": "CPU cycles at the platform clock; s and r dimensionless",
            "clock_hz": CLOCK_HZ,
            "M_formula": "M = MA = N*H + H*O",
        },
        "provenance": provenance,
        "series_analysis": series_results,
        "primary_series": {
            platform: {ds: rec["series"] for ds, rec in recs.items()}
            for platform, recs in primary_by_platform.items()
        },
        "dense_fit": dense_fits,
        "ann_fit": ann_fits,
        "ann_fit_logs_esp32": ann_log_fits["esp32"],
        "a3_control_increment": a3_control,
        "microkernel_esp32": micro,
        "microkernel_stm32": micro_stm32,
        "layout_model": layout_model,
        "stm32_status": "AVAILABLE",
        "layout_model_comparison": {
            d: {
                "esp32_layout_spread_max_ratio": micro["datasets"][d]["layout_spread_max_ratio"] if micro else None,
                "stm32_layout_spread_max_ratio": micro_stm32["datasets"][d]["layout_spread_max_ratio"] if micro_stm32 else None,
                "esp32_model_max_rel_error": micro["datasets"][d]["max_abs_rel_error"] if micro else None,
                "stm32_model_max_rel_error": micro_stm32["datasets"][d]["max_abs_rel_error"] if micro_stm32 else None,
            }
            for d in ("mnist", "shd", "nmnist")
        },
        "board_ann_increment": {
            "source": "board_runs_2026-11-26",
            "gate_use": "Board ANN baseline increment only; A5 still requires microkernel a/b/c0/c1 calibration.",
            "points": board_points,
            "fit": board_ann_fit,
        },
        "cross_platform_boundary": {
            "esp32_ann_slope_cycles_per_synapse": board_ann_fit["aA_cycles_per_synapse"],
            "stm32_ann_slope_cycles_per_synapse": ann_log_fits["stm32"]["aA_cycles_per_synapse"],
            "runtime_difference": (
                "ESP32 uses a portable custom INT8 FC runtime; STM32 uses X-CUBE-AI/CMSIS-NN. "
                "The per-synapse difference is primarily a runtime-implementation difference."
            ),
            "timing_scope_difference": (
                "ANN timing covers ann_infer only; B/C timing includes the full T x N scan and trace writes. "
                "A/B ratios must not be presented as a hardware-only architecture conclusion."
            ),
        },
        "low_density_nonlinearity": plateau,
        "key_interval_summary": {
            "all_series_under_20pct": key_pass,
            "all_series_claim_allowed": key_claim,
            "note": (
                "all_series_under_20pct 只代表样本内一致性；对外结论以 all_series_claim_allowed 为准。"
            ),
            "checks": key_checks,
        },
        "frozen_control_check": frozen_control_check,
        "identifiability": [
            "C(s) slope is identifiable within a series, but the slope differs by occupancy regime.",
            "c0 and R enter C only through the intercept T*c0+R and are not separately identifiable from C(s).",
            "Dense a and b are exactly determined only when R is fixed (R=0 fit has 1 residual degree of freedom); the 3-parameter fit has 0 degrees of freedom.",
            "ANN aA and cA use three dataset points, leaving 1 residual degree of freedom; the ESP32 ANN baseline exists but a negative cA is not identifiable as a physical constant.",
            "ESP32 low-density sparse cycles are not a function of s alone, so a single linear c1 cannot describe the full range.",
            "Microkernel measurements varying one factor at a time are still required by V2 section 4.4.",
        ],
        "missing_for_gate": [
            "Platform microkernel timings for a, b, c0, c1 with the shared timing interface (>=6 rounds, alternating order).",
            "Separation of hidden-spike/membrane-update cost from input-accumulation cost in C.",
            "ESP32 ANN baseline now exists, but A5 still needs microkernel a/b/c0/c1 separation; the ANN slope is not a substitute.",
            "Independent verification of c0 and R separation; current fits only identify T*c0+R.",
            "Board authorization and measurement for any new calibration run.",
            "No measurement exists inside the V2 section 5.2 frozen control interval [0.975,0.980]; "
            "the A3 density grid must add that point (V2 section 5.2 requires re-measuring it on a new build).",
        ],
        "limitations": [
            "This is a post-hoc fit of existing whole-kernel logs, not the A5 microkernel calibration.",
            "Existing synthetic sweeps are board-measured but were not collected under the A5 microkernel protocol.",
            "A5 remains PENDING_CALIBRATION; no A5 pass is claimed.",
            "Dense b is small and can be negative within noise because dense cost is synapse-dominated across three datasets; it is reported with R fixed to 0 and must not be quoted as a standalone physical per-hidden-step cost (V2 A8).",
            "The high- and low-density series come from different builds; they are reported separately and not concatenated.",
            "Timer boundaries are the original per-project boundaries; they are consistent within a series but not re-audited here.",
            "key_interval errors are in-sample; the leave-one-out column is the honest out-of-sample estimate and is larger.",
            "Model r* values that fall beyond measured r are labelled NOT_RESOLVED_REQUIRES_A3_GRID and must not be quoted as break-even densities.",
            "The stm32/mnist high-density bracket sits in the region Phase 1 D-05 invalidated; it is kept for audit only.",
            "The ESP32 ANN increment is a board baseline, not an A5 microkernel calibration; its negative cA is a residual offset and must not be quoted as a physical constant.",
            "ESP32 and STM32 ANN slopes come from different runtimes (portable INT8 C versus X-CUBE-AI/CMSIS-NN); the ratio is not a pure hardware comparison.",
            "ANN timing covers ann_infer only, while B/C timing includes the full T x N scan and trace writes; A/B ratios are not like-for-like architecture evidence.",
        ],
        "reproduction": "python -u acceptance/tier2/a5_a6_prep/a5_calibrate.py",
    }
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(result)
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")
    print(f"wrote {OUT_MD.relative_to(ROOT)}")
    print(
        f"status={result['status']} gate={result['gate_status']} "
        f"key_in_sample_pass={key_pass} key_claim_allowed={key_claim} "
        f"control_pts={frozen_control_check['measurements_in_frozen_control_interval']} "
        f"usable_brackets={frozen_control_check['series_with_usable_bracket_over_control_interval']}"
    )


def fmt(v, digits=2):
    if v is None:
        return "n/a"
    return f"{v:,.{digits}f}"


def write_markdown(result):
    lines = []
    lines.append("# A5 临时标定（既有冻结日志事后拟合）")
    lines.append("")
    lines.append(f"- 生成时间：{result['generated_at']}")
    lines.append(f"- 状态：**{result['status']}**；门禁：**{result['gate_status']}**；版本：{result['version']}（取代 {result.get('supersedes','—')}）")
    lines.append("- 边界：这不是 V2 §4.4 要求的微内核标定；未新增测量；A5 未通过。")
    fc = result["frozen_control_check"]
    lines.append(
        f"- V2 §5.2 冻结对照区间 [{FROZEN_CONTROL_INTERVAL[0]:.3f}, {FROZEN_CONTROL_INTERVAL[1]:.3f}]："
        f"原有 {len(result['series_analysis'])} 条序列内实测点为 0；A3 增量已补 ESP32 6 点"
        f"（0.975/0.98 × 3 布局 × 6 轮），STM32 仍为 0；合计计数 "
        f"**{fc['measurements_in_frozen_control_interval']}**，判废区间 {fc['measurements_in_invalidated_interval']} 点。"
    )
    lines.append(
        "- 覆盖 V2 §5.2 对照区间的实测括号（可作结论）："
        + ("、".join(fc["series_with_usable_bracket_over_control_interval"]) or "无")
        + "；判废或不覆盖的括号（仅审计）："
        + ("、".join(fc["superseded_brackets"]) or "无")
        + "。"
    )
    lines.append(f"- 修订依据：{result['corrections_reference']}（C-1/C-2/C-3）。")
    lines.append("")
    lines.append("## 模型")
    lines.append("")
    lines.append("`B = T*(a*M + b*H) + R`；`C = T*c0 + c1*N*s + R`；`A = aA*MA + cA`；`M = N*H + H*O`，`s = r*T`，T=25。")
    lines.append("")
    lines.append("## 分段 C(s) 拟合与断点")
    lines.append("")
    lines.append("| 平台 | 数据集 | 序列 | 点数 | r 范围 | 选用拟合 | c1 | c1/H | 选用 R² | 全段 R² | 全段最大误差 | 样本内误差 | LOO 误差 | <20%（内/外） | 模型 r* | 实测括号 | 断点状态 |")
    lines.append("| --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- |")
    for rec in result["series_analysis"]:
        fit = rec["C_fit"]
        key = rec["key_interval"]
        cross = rec["crossing_model"]
        bracket = rec["observed_crossing_bracket"]
        if bracket and bracket.get("validity") == "SUPERSEDED_BY_PHASE1_D05":
            bracket_text = f"{bracket['lower_r']:.6f}–{bracket['upper_r']:.6f}（D-05 判废）"
        elif bracket:
            bracket_text = f"{bracket['lower_r']:.6f}–{bracket['upper_r']:.6f}" + (
                "" if bracket.get("spans_frozen_control_interval") else "（未覆盖对照区间）"
            )
        else:
            bracket_text = "未分辨"
        if cross["r_star_usable_for_conclusion"]:
            r_star_text = f"{cross['r_star']:.4f}"
        elif cross["extrapolated_beyond_observed_r"]:
            r_star_text = f"外推 {cross['r_star']:.4f}（不作结论）" if cross["r_star"] is not None else "外推（不作结论）"
        else:
            r_star_text = f"{cross['r_star']:.4f}（括号无效）" if cross["r_star"] is not None else "n/a"
        loo = key["out_of_sample_loo_max_abs_rel_error"]
        loo_text = "n/a" if loo is None else f"{100*loo:.2f}%"
        lines.append(
            f"| {rec['platform']} | {rec['dataset']} | {rec['series']} | {rec['points']} | "
            f"{rec['r_min']:.4f}–{rec['r_max']:.4f} | {rec['chosen_fit']} | "
            f"{fmt(fit['c1_cycles_per_input_cell_step'])} | "
            f"{fmt(fit['c1_over_H_cycles_per_synapse_cell_step'])} | "
            f"{fmt(fit['r2'], 4)} | {fmt(rec['fit_all_points']['r2'], 4)} | "
            f"{100*rec['fit_all_points']['max_abs_rel_error']:.2f}% | "
            f"{100*key['max_abs_rel_error']:.2f}% | {loo_text} | "
            f"{'PASS' if key['pass_20pct'] else 'FAIL'}/{'PASS' if key['pass_20pct_out_of_sample'] else 'FAIL'} | "
            f"{r_star_text} | {bracket_text} | {cross['breakpoint_status']} |"
        )
    lines.append("")
    lines.append(
        "样本内误差在参与拟合的点上计算，只表示分段线性形式与自身数据一致；LOO 误差为留一外推估计。"
        "只有两者都 <20% 且对照区间被实测覆盖或跨越时 `claim_allowed` 才为 true。"
    )
    lines.append("")
    lines.append("`c1` 单位为 cycles/(占用输入格·步)；`c1/H` 为每突触每步的边际成本，可与稠密 a 对照。不同密度段来自不同构建，未拼接。")
    lines.append("")
    lines.append("ESP32 MNIST 的“全段 R²/全段最大误差”反映低密度非线性；断点与关键区间使用高密度段拟合，因此两者会同时出现，不能混读。")
    lines.append("")
    lines.append("## 低密度非线性证据")
    lines.append("")
    nl = result["low_density_nonlinearity"]
    lines.append(
        f"- ESP32 MNIST 在 r={nl['r_range'][0]:.4f}–{nl['r_range'][1]:.4f} 内，B 基本不变，"
        f"而 C 从 {fmt(nl['C_min'],0)} 跳到 {fmt(nl['C_max'],0)} cycles（{nl['step_ratio']:.1f}×）。"
    )
    lines.append("- 说明 C 主要由隐藏活动/状态更新触发，而非仅由输入占用格 s 决定；单一线性 c1 无法覆盖全区间。")
    lines.append("")
    lines.append("## 稠密 B 拟合（跨数据集）")
    lines.append("")
    for platform, fit in result["dense_fit"].items():
        r0 = fit["fit_R0"]
        lines.append(
            f"- **{platform}** R=0 两参数：a={r0['a_cycles_per_synapse_step']:.3f} cycles/synapse/step，"
            f"b={r0['b_cycles_per_hidden_step']:.3f} cycles/hidden/step。"
        )
        if fit["fit_exact_with_R"]:
            ex = fit["fit_exact_with_R"]
            lines.append(
                f"  - 三参数精确解（0 自由度）：a={ex['a']:.3f}，b={ex['b']:.3f}，R={ex['R']:.1f} cycles。"
            )
        for rec in fit["records"]:
            lines.append(
                f"  - {rec['dataset']}（{rec['series_used']}）：实测 {fmt(rec['B'],1)}，"
                f"R=0 预测 {fmt(rec['predicted_R0'],1)}（{100*rec['rel_error_R0']:.2f}%）。"
            )
    lines.append("")
    lines.append("## ANN 拟合")
    lines.append("")
    stm32 = result["ann_fit"]["stm32"]
    lines.append(
        f"- **stm32（既有日志）**：aA={stm32['aA_cycles_per_synapse']:.3f} cycles/synapse，"
        f"cA={stm32['cA_cycles']:.1f} cycles（{stm32['degrees_of_freedom']} 自由度）。"
    )
    for rec in stm32["records"]:
        lines.append(
            f"  - {rec['dataset']}: 实测 {fmt(rec['A'],1)}，预测 {fmt(rec['predicted'],1)} "
            f"（{100*rec['rel_error']:.2f}%）。"
        )
    esp = result["ann_fit"]["esp32"]
    lines.append(
        f"- **esp32（2026-11-26 板端六轮）**：OLS aA={esp['aA_cycles_per_synapse']:.3f} cycles/synapse，"
        f"cA={esp['cA_cycles']:.1f} cycles；cA 状态 `{esp['cA_status']}`。"
    )
    lines.append(
        f"  - 单数据集斜率 {esp['slope_range_cycles_per_synapse'][0]:.3f}–"
        f"{esp['slope_range_cycles_per_synapse'][1]:.3f} cycles/synapse；"
        f"OLS 最大相对残差 {100*esp['max_abs_rel_error']:.2f}%。"
    )
    lines.append(
        f"  - cA=0 约束斜率 {esp['cA_zero_constrained_slope_cycles_per_synapse']:.3f}，"
        f"最大相对残差 {100*esp['cA_zero_constrained_max_abs_rel_error']:.2f}%。"
    )
    for rec in esp["records"]:
        lines.append(
            f"  - {rec['dataset']}: 实测六轮中位数 {fmt(rec['A'],1)}，"
            f"斜率 {rec['slope_cycles_per_synapse']:.3f}，OLS 相对残差 {100*rec['rel_error']:.2f}%。"
        )
    lines.append("")
    lines.append("## 跨平台边界（F-5）")
    lines.append("")
    cp = result["cross_platform_boundary"]
    lines.append(
        f"- ESP32 ANN 斜率为 {cp['esp32_ann_slope_cycles_per_synapse']:.3f} cycles/synapse，"
        f"STM32 为 {cp['stm32_ann_slope_cycles_per_synapse']:.3f}；"
        "差异主要来自运行库实现（portable INT8 C 对 X-CUBE-AI/CMSIS-NN），不是纯硬件差异。"
    )
    lines.append("- ANN 只计 `ann_infer`；B/C 计完整 T×N 扫描与 trace 写入。A/B 比值不能写成纯架构结论。")
    lines.append("")
    a3 = result.get("a3_control_increment")
    if a3:
        lines.append("## A3 控制点增量（ESP32 三数据集）")
        lines.append("")
        lines.append("| 数据集 | 0.975 C/B | 0.980 C/B | 跨 1? | 结论 |")
        lines.append("| --- | ---: | ---: | --- | --- |")
        for dataset_name, rec in a3["esp32_datasets"].items():
            br = rec["crossing_bracket"]
            conclusion = "括号 [0.975,0.98]" if br["crosses_one"] else "未分辨（C 两点均慢）"
            lines.append(
                f"| {dataset_name} | {br['lower_C_over_B']:.6f} | {br['upper_C_over_B']:.6f} | "
                f"{br['crosses_one']} | {conclusion} |"
            )
        lines.append("")
        lines.append("- STM32 在 0.975/0.980 仍为 0 布局且硬件被用户移除；A3 双平台门禁仍 PENDING。")
        lines.append("")
    if result.get("microkernel_esp32"):
        m = result["microkernel_esp32"]
        lines.append("## A5 K0–K5 微内核（ESP32）")
        lines.append("")
        lines.append(f"- 状态：`{m['status']}`；STM32：`{m['stm32_status']}`。")
        lines.append("| 数据集 | 选用模型 | max rel | LOO | 布局最大/最小 | 模型充分? |")
        lines.append("| --- | --- | ---: | ---: | ---: | --- |")
        for d, v in m["datasets"].items():
            loo = v["loo_max_abs_rel_error"]
            loo_text = f"{100*loo:.2f}%" if loo is not None else "n/a"
            lines.append(
                f"| {d} | {v['chosen_model']} | {100*v['max_abs_rel_error']:.2f}% | {loo_text} | "
                f"{v['layout_spread_max_ratio']:.2f}× | {'YES' if v['model_adequate'] else 'NO'} |"
            )
        lines.append("")
        lines.append("- 结论：C 成本由布局/非零字节支配，V2 线性 c1 在布局变化下不可辨识；A5 保持 PENDING。")
        lines.append("")
    if result.get("layout_model_comparison"):
        lines.append("## A5 K0–K5 双平台对比")
        lines.append("")
        lines.append("| 数据集 | ESP32 布局比 | STM32 布局比 | ESP32 max rel | STM32 max rel |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for d, v in result["layout_model_comparison"].items():
            lines.append(f"| {d} | {v['esp32_layout_spread_max_ratio']:.2f}× | "
                         f"{v['stm32_layout_spread_max_ratio']:.2f}× | "
                         f"{100*v['esp32_model_max_rel_error']:.1f}% | {100*v['stm32_model_max_rel_error']:.1f}% |")
        lines.append("")
        lines.append("- STM32 的 C 成本对布局远不敏感（1.2×），但线性/协变量模型仍超过 20%；两平台均不能宣称 c1 标定。")
        lines.append("")
    if result.get("layout_model"):
        lm = result["layout_model"]
        st = lm["stability"]
        lines.append("## 布局感知模型（新版本，仅引用）")
        lines.append("")
        lines.append(f"- `{lm['model_version']}` 状态：`{lm['status']}`；最佳模型 `{lm['best_model']}`。")
        lines.append(
            f"- 样本内 max {100*st['in_sample_max']:.1f}%，LOO max {100*st['loo_max']:.1f}%，"
            f"布局留出 max {100*st['layout_holdout_max']:.1f}%，密度留出 max {100*st['level_holdout_max']:.1f}%，"
            f"K3 外部 max {100*st['k3_external_max']:.1f}%。"
        )
        lines.append("- 该模型不改变 A5 门禁；V2 `c1` 未被宣称标定，A5 仍 PENDING。")
        lines.append("")
    lines.append("## 可辨识性与限制")
    lines.append("")
    for item in result["identifiability"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("## 断点结论边界")
    lines.append("")
    for rec in result["series_analysis"]:
        cross = rec["crossing_model"]
        b = rec["observed_crossing_bracket"]
        precision = ""
        if b and b.get("usable_for_conclusion"):
            width = (b["upper_r"] - b["lower_r"]) / 2.0
            precision = f"，括号宽度 ±{width:.3f}（受该构建密度网格分辨率限制）"
        lines.append(
            f"- {rec['platform']}/{rec['dataset']}/{rec['series']}：{cross['breakpoint_status']}"
            f"（r*={fmt(cross['r_star'], 4)}，实测 r≤{rec['r_max']:.4f}，"
            f"provenance={rec['provenance_status']}{precision}）。"
        )
    lines.append("")
    lines.append("A5 仍需微内核实测；本文件只证明拟合管线可用、给出分段临时常数，并记录现有整核数据不支持单一线性 c1。ESP32 A3 已在 [0.975,0.980] 内补测 6 点并夹住 C/B=1；STM32 仍需补测后才能形成双平台结论。")
    lines.append("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()