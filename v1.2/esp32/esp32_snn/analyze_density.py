import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description="Summarize the ESP32-S3 crossover refinement.")
    parser.add_argument("refinement", type=Path)
    args = parser.parse_args()
    root = args.refinement
    cases = json.loads((root / "vectors.json").read_text())["firmware_selftest"]["cases"]
    rates = {case["name"]: case["input_spike_rate"] for case in cases}
    runs, order = defaultdict(dict), {}
    with (root / "results" / "cycles.csv").open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            trial = int(row["Trial"])
            key = (row["Case"], row["Engine"])
            if row["ClockHz"] != "240000000" or key in runs[trial]:
                raise ValueError("Duplicate or invalid timing")
            if order.setdefault(trial, row["RunFirst"]) != row["RunFirst"]:
                raise ValueError("Inconsistent execution order")
            runs[trial][key] = int(row["Cycles"])
    expected = {(case, engine) for case in rates for engine in ("dense", "sparse")}
    if Counter(order.values()) != {"dense": 2, "sparse": 2} or any(set(run) != expected for run in runs.values()):
        raise ValueError("Expected four complete and order-balanced runs")
    deltas = defaultdict(list)
    for run in runs.values():
        for case, rate in rates.items():
            deltas[rate].append(run[case, "sparse"] - run[case, "dense"])
    rows = []
    for rate, values in sorted(deltas.items()):
        rows.append({
            "input_spike_rate": rate, "paired_measurements": len(values),
            "delta_cycles_median": median(values), "delta_cycles_min": min(values),
            "delta_cycles_max": max(values), "sparse_faster": sum(x < 0 for x in values),
            "dense_faster": sum(x > 0 for x in values),
        })
    with (root / "results" / "density_summary.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    faster = [row for row in rows if row["delta_cycles_max"] < 0]
    slower = [row for row in rows if row["delta_cycles_min"] > 0]
    bounds = [(lo, hi) for lo in faster for hi in slower if lo["input_spike_rate"] < hi["input_spike_rate"]]
    report = {
        "verified_outputs": len(expected) * len(runs),
        "closest_measured_bracket": min(
            bounds, key=lambda pair: pair[1]["input_spike_rate"] - pair[0]["input_spike_rate"]
        ) if bounds else None,
        "mixed_sign_rates": [row["input_spike_rate"] for row in rows
                             if row["delta_cycles_min"] < 0 < row["delta_cycles_max"]],
    }
    result = json.dumps(report, indent=2) + "\n"
    (root / "results" / "summary.json").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
