import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description="Analyze paired event-model timings from STM32.")
    for name in ("report", "results", "quantization"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    cases = report["firmware_selftest"]["cases"]
    engines = ("ann", "dense", "sparse")
    expected = {(case["name"], engine) for case in cases for engine in engines}
    runs = defaultdict(dict)
    starts = {}
    with (args.results / "cycles.csv").open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            trial, key = int(row["Trial"]), (row["Case"], row["Engine"])
            if int(row["ClockHz"]) != 168_000_000 or key in runs[trial]:
                raise ValueError(f"Invalid timing row {trial}, {key}")
            if starts.setdefault(trial, row["RunFirst"]) != row["RunFirst"]:
                raise ValueError(f"Mixed starting order inside trial {trial}")
            runs[trial][key] = int(row["Cycles"])
    if len(runs) != 6 or any(set(run) != expected for run in runs.values()):
        raise ValueError("Incomplete event benchmark runs")
    if Counter(starts.values()) != {"dense": 3, "sparse": 3}:
        raise ValueError("Expected balanced start order")
    if any((args.results / f"serial_run_{trial:02}.log").read_text().splitlines()[-1] != "SELFTEST PASS"
           for trial in runs):
        raise ValueError("At least one trial did not end in SELFTEST PASS")

    rows = []
    for case in cases:
        name = case["name"]
        row = {key: case[key] for key in
               ("name", "test_index", "label", "ann_prediction", "snn_prediction", "input_spike_rate")}
        for engine in engines:
            values = [run[name, engine] for run in runs.values()]
            row[f"{engine}_median_cycles"] = median(values)
            row[f"{engine}_min_cycles"] = min(values)
            row[f"{engine}_max_cycles"] = max(values)
        rows.append(row)

    timing = {}
    for engine in engines:
        values = [row[f"{engine}_median_cycles"] / 168000 for row in rows]
        timing[engine] = {"median_ms": median(values), "min_ms": min(values), "max_ms": max(values)}
    accuracy = {}
    for engine in ("ann", "snn"):
        metrics = json.loads((args.quantization / engine / "metrics.json").read_text(encoding="utf-8"))
        total = metrics["test_count"]
        accuracy[engine] = {
            "test_count": total, "float_accuracy": metrics["float_correct"] / total,
            "int8_accuracy": metrics["int8_correct"] / total,
        }
    rates = [row["input_spike_rate"] for row in rows]
    result = {
        "dataset": report["dataset"], "clock_hz": 168_000_000, "balanced_test_sample_count": len(cases),
        "repetitions": len(runs), "verified_outputs": len(expected) * len(runs),
        "input_spike_rate": {"min": min(rates), "median": median(rates), "max": max(rates)},
        "desktop_full_test_accuracy": accuracy, "board_inference_timing": timing,
        "sparse_faster_than_ann_pairs": sum(
            run[case["name"], "sparse"] < run[case["name"], "ann"] for run in runs.values() for case in cases
        ),
        "sparse_faster_than_dense_pairs": sum(
            run[case["name"], "sparse"] < run[case["name"], "dense"] for run in runs.values() for case in cases
        ),
        "inference_pairs": len(runs) * len(cases),
    }
    with (args.results / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    (args.results / "summary.json").write_text(payload + "\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
