import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description="Summarize paired STM32 sparse/dense timings.")
    parser.add_argument("report", type=Path)
    parser.add_argument("timings", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    cases = report["firmware_selftest"]["cases"]
    bits = report["crossover"]["bits_per_raster"]
    trials = defaultdict(dict)
    run_first = {}
    with args.timings.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            if int(row["ClockHz"]) != 168_000_000:
                raise ValueError("Expected timings at 168 MHz")
            trial = int(row["Trial"])
            order = row["RunFirst"]
            if order not in ("dense", "sparse") or run_first.setdefault(trial, order) != order:
                raise ValueError(f"Inconsistent engine order in trial {trial}")
            timings = trials[trial]
            key = (row["Case"], row["Engine"])
            if key in timings:
                raise ValueError(f"Duplicate timing: {key}")
            timings[key] = int(row["Cycles"])
    expected = {(case["name"], engine) for case in cases for engine in ("dense", "sparse")}
    if not trials or any(set(run) != expected for run in trials.values()):
        raise ValueError("Missing or unexpected timing rows")
    orders = Counter(run_first.values())
    if orders["dense"] != orders["sparse"]:
        raise ValueError(f"Starting order was not balanced: {orders}")

    deltas_by_level = defaultdict(list)
    layout_rows = []
    for case_index, case in enumerate(cases):
        name = case["name"]
        dense = [run[name, "dense"] for run in trials.values()]
        sparse = [run[name, "sparse"] for run in trials.values()]
        differences = [s - d for s, d in zip(sparse, dense)]
        dense_first = []
        sparse_first = []
        for trial, difference in zip(trials, differences):
            starts_dense = (run_first[trial] == "dense") != (case_index % 2 == 1)
            (dense_first if starts_dense else sparse_first).append(difference)
        zeros = case["zero_bits"]
        deltas_by_level[zeros].extend(differences)
        layout_rows.append({
            "case": name, "zero_bits": zeros, "input_rate": (bits - zeros) / bits,
            "dense_median_cycles": median(dense), "sparse_median_cycles": median(sparse),
            "delta_median_cycles": median(differences), "delta_min_cycles": min(differences),
            "delta_max_cycles": max(differences),
            "delta_dense_first_median_cycles": median(dense_first),
            "delta_sparse_first_median_cycles": median(sparse_first),
        })

    level_rows = []
    layout_counts = Counter(case["zero_bits"] for case in cases)
    for zeros, deltas in sorted(deltas_by_level.items(), reverse=True):
        level_rows.append({
            "zero_bits": zeros, "input_rate": (bits - zeros) / bits,
            "layouts": layout_counts[zeros], "pairs": len(deltas),
            "delta_median_cycles": median(deltas), "delta_min_cycles": min(deltas),
            "delta_max_cycles": max(deltas), "sparse_wins": sum(d < 0 for d in deltas),
            "dense_wins": sum(d > 0 for d in deltas),
        })
    for name, rows in (("layouts.csv", layout_rows), ("density_summary.csv", level_rows)):
        with (args.output_dir / name).open("w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    for row in level_rows:
        print(f"{row['zero_bits']:4} zero bits  {row['input_rate']:10.5%}  "
              f"delta {row['delta_median_cycles']:9.0f} "
              f"[{row['delta_min_cycles']}, {row['delta_max_cycles']}]  "
              f"sparse wins {row['sparse_wins']}/{row['pairs']}")


if __name__ == "__main__":
    main()
