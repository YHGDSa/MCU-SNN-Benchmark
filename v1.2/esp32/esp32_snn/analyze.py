import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description="Compare the ESP32-S3 SNN benchmark with matching STM32 tests.")
    parser.add_argument("project", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("stm32_artifacts", type=Path)
    args = parser.parse_args()
    cases = json.loads((args.project / "vectors.json").read_text())["firmware_selftest"]["cases"]
    expected = {(case["name"], engine) for case in cases for engine in ("dense", "sparse")}
    runs, first = defaultdict(dict), {}
    with (args.results / "cycles.csv").open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            trial = int(row["Trial"])
            key = (row["Case"], row["Engine"])
            if int(row["ClockHz"]) != 240_000_000 or key in runs[trial]:
                raise ValueError(f"Invalid ESP32 timing row {trial}, {key}")
            if first.setdefault(trial, row["RunFirst"]) != row["RunFirst"]:
                raise ValueError(f"Inconsistent order for trial {trial}")
            runs[trial][key] = int(row["Cycles"])
    if len(runs) != 6 or any(set(run) != expected for run in runs.values()):
        raise ValueError("Expected six complete sweeps")
    if Counter(first.values()) != {"dense": 3, "sparse": 3}:
        raise ValueError("Expected both initial execution orders equally often")

    stm32 = {}
    for folder in ("stm32_board_results", "stm32_three_engine_results", "stm32_crossover_results"):
        cycles = defaultdict(list)
        with (args.stm32_artifacts / folder / "cycles.csv").open(newline="", encoding="utf-8-sig") as source:
            for row in csv.DictReader(source):
                if row["Engine"] in ("dense", "sparse"):
                    cycles[row["Case"], row["Engine"]].append(int(row["Cycles"]))
        for key, series in cycles.items():
            stm32[key] = median(series) / 168000

    rows, densities = [], defaultdict(list)
    for case in cases:
        name = case["name"]
        times = {engine: [run[name, engine] for run in runs.values()] for engine in ("dense", "sparse")}
        delta = [s - d for s, d in zip(times["sparse"], times["dense"])]
        row = {"case": name, "input_spike_rate": case["input_spike_rate"], "zero_bits": case["zero_bits"],
               "delta_cycles_median": median(delta), "delta_cycles_min": min(delta), "delta_cycles_max": max(delta),
               "sparse_wins": sum(d < 0 for d in delta)}
        for engine, series in times.items():
            row[f"esp32_{engine}_median_cycles"] = median(series)
            row[f"esp32_{engine}_median_ms"] = median(series) / 240000
            row[f"stm32_{engine}_median_ms"] = stm32[name, engine]
        rows.append(row)
        if not name.startswith("mnist-"):
            densities[case["input_spike_rate"]].extend(delta)
    density_rows = [{
        "input_spike_rate": rate, "pairs": len(deltas), "delta_cycles_median": median(deltas),
        "delta_cycles_min": min(deltas), "delta_cycles_max": max(deltas),
        "sparse_wins": sum(d < 0 for d in deltas),
    } for rate, deltas in sorted(densities.items())]
    for file, records in (("cross_platform_samples.csv", rows), ("density_summary.csv", density_rows)):
        with (args.results / file).open("w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)

    mnist = [row for row in rows if row["case"].startswith("mnist-")]
    faster = [row for row in density_rows if row["delta_cycles_max"] < 0]
    slower = [row for row in density_rows if row["delta_cycles_min"] > 0]
    brackets = [
        [lower["input_spike_rate"], next(high["input_spike_rate"] for high in slower
                                        if high["input_spike_rate"] > lower["input_spike_rate"])]
        for lower in faster
        if any(high["input_spike_rate"] > lower["input_spike_rate"] for high in slower)
    ]
    summary = {
        "clock_hz": 240_000_000, "cases": len(cases), "repeats": len(runs),
        "verified_outputs": len(expected) * len(runs), "mnist_cases": len(mnist),
        "mnist_median_ms": {f"{board}_{engine}": median(
            row[f"{board}_{engine}_median_ms"] for row in mnist
        ) for board in ("esp32", "stm32") for engine in ("dense", "sparse")},
        "mnist_sparse_wins": sum(row["sparse_wins"] for row in mnist),
        "narrowest_measured_bracket": min(brackets, key=lambda pair: pair[1] - pair[0]) if brackets else None,
    }
    payload = json.dumps(summary, indent=2)
    (args.results / "summary.json").write_text(payload + "\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
