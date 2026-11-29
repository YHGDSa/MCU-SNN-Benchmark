import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description="Check and summarize three-engine STM32 timings.")
    parser.add_argument("report", type=Path)
    parser.add_argument("timings", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    cases = report["firmware_selftest"]["cases"]
    expected = {
        (case["name"], engine)
        for case in cases
        for engine in (("dense", "sparse", "ann") if "ann_hash" in case else ("dense", "sparse"))
    }
    measurements = defaultdict(dict)
    orders = {}
    with args.timings.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            trial = int(row["Trial"])
            case_engine = row["Case"], row["Engine"]
            if int(row["ClockHz"]) != 168_000_000 or case_engine in measurements[trial]:
                raise ValueError(f"Invalid or duplicate timing: {trial}, {case_engine}")
            if orders.setdefault(trial, row["RunFirst"]) != row["RunFirst"]:
                raise ValueError(f"Inconsistent engine order in trial {trial}")
            measurements[trial][case_engine] = int(row["Cycles"])
    if len(measurements) != 6 or any(set(run) != expected for run in measurements.values()):
        raise ValueError("Expected six complete measurement trials")
    if Counter(orders.values()) != {"dense": 3, "sparse": 3}:
        raise ValueError("Starting order was not balanced")

    rows = []
    for case in cases:
        name = case["name"]
        row = {
            "case": name, "input_spike_rate": case["input_spike_rate"],
            "mnist_test_index": case.get("mnist_test_index"), "label": case.get("label"),
            "ann_prediction": case.get("ann_prediction"), "snn_prediction": case.get("snn_prediction"),
        }
        for engine in ("ann", "dense", "sparse"):
            cycles = [run[name, engine] for run in measurements.values() if (name, engine) in run]
            row.update({
                f"{engine}_cycles_min": min(cycles) if cycles else None,
                f"{engine}_cycles_median": median(cycles) if cycles else None,
                f"{engine}_cycles_max": max(cycles) if cycles else None,
            })
        rows.append(row)
    mnist = [row for row in rows if row["ann_cycles_median"] is not None]
    summary = {"clock_hz": 168_000_000, "repetitions": 6,
               "verified_outputs": len(expected) * len(measurements), "mnist_images": len(mnist)}
    for engine in ("ann", "dense", "sparse"):
        case_medians = [row[f"{engine}_cycles_median"] for row in mnist]
        summary[engine] = {
            "min_case_median_ms": min(case_medians) / 168000,
            "median_case_median_ms": median(case_medians) / 168000,
            "max_case_median_ms": max(case_medians) / 168000,
        }
    paired_ratios = [row["sparse_cycles_median"] / row["ann_cycles_median"] for row in mnist]
    summary["sparse_over_ann_paired_median"] = median(paired_ratios)
    summary["sparse_faster_than_ann_mnist_pairs"] = sum(
        run[row["case"], "sparse"] < run[row["case"], "ann"]
        for row in mnist for run in measurements.values()
    )
    summary["mnist_paired_trials"] = len(mnist) * len(measurements)
    with (args.output_dir / "summary.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    deltas = defaultdict(list)
    reference = {
        trial: median(run[row["case"], "ann"] for row in mnist)
        for trial, run in measurements.items()
    }
    for row in rows:
        if row["case"].startswith("spikes-"):
            spikes = int(row["case"].split("-")[1])
            for trial, run in measurements.items():
                deltas[spikes].append(run[row["case"], "sparse"] - reference[trial])
    if deltas:
        rate = {int(row["case"].split("-")[1]): row["input_spike_rate"]
                for row in rows if row["case"].startswith("spikes-")}
        reference_rows = [
            {
                "spikes": spikes, "input_spike_rate": rate[spikes], "comparisons": len(values),
                "delta_median_cycles": median(values), "delta_min_cycles": min(values),
                "delta_max_cycles": max(values), "sparse_faster": sum(value < 0 for value in values),
            }
            for spikes, values in sorted(deltas.items())
        ]
        with (args.output_dir / "ann_latency_reference.csv").open("w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=reference_rows[0])
            writer.writeheader()
            writer.writerows(reference_rows)
    content = json.dumps(summary, indent=2) + "\n"
    (args.output_dir / "summary.json").write_text(content, encoding="utf-8")
    print(content, end="")
    for row in rows:
        if row["ann_cycles_median"] is None and not deltas:
            print(f"{row['case']:20} sparse {row['sparse_cycles_median'] / 168000:.4f} ms "
                  f"at actual input rate {row['input_spike_rate']:.5%}")


if __name__ == "__main__":
    main()
