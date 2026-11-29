import argparse
import csv
import hashlib
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd


def audit_mnist(project):
    audited = {}
    for folder, rounds in (("results", 6), ("refinement/results", 4)):
        base = project / folder
        manifest = json.loads((project / ("vectors.json" if folder == "results" else "refinement/vectors.json")).read_text())
        expected = {case["name"]: case["hash"] for case in manifest["firmware_selftest"]["cases"]}
        records = []
        orders = []
        pattern = re.compile(r"^(\S+) (dense|sparse) (PASS|FAIL) cycles=(\d+) hash=(\d+)$")
        for trial, path in enumerate(sorted(base.glob("serial_run_*.log")), 1):
            lines = path.read_text(encoding="ascii").splitlines()
            assert lines[0] == "SNN_SELFTEST clock_hz=240000000"
            orders.append(lines[1].removeprefix("SNN_ORDER first="))
            assert lines[-1] == "SELFTEST PASS"
            seen = set()
            for line in lines[2:-1]:
                match = pattern.fullmatch(line)
                assert match, line
                name, engine, status, cycles, digest = match.groups()
                assert status == "PASS" and int(digest) == expected[name] and int(cycles) > 0
                assert (name, engine) not in seen
                seen.add((name, engine))
                records.append({"trial": trial, "case": name, "engine": engine, "cycles": int(cycles)})
            assert seen == {(name, engine) for name in expected for engine in ("dense", "sparse")}
        assert len(records) == len(expected) * 2 * rounds
        assert Counter(orders) == {"dense": rounds // 2, "sparse": rounds // 2}
        audited[folder] = {"verified_output_checks": len(records), "cases": len(expected), "rounds": rounds,
                           "run_start_engines": orders}
        if folder == "refinement/results":
            deltas = defaultdict(list)
            for row in records:
                if not row["case"].startswith("mnist-"):
                    deltas[row["case"]].append(row)
            by_rate = defaultdict(list)
            for name, rows in deltas.items():
                engines = defaultdict(list)
                for row in rows:
                    engines[row["engine"]].append(row["cycles"])
                rate = next(case["input_spike_rate"] for case in manifest["firmware_selftest"]["cases"] if case["name"] == name)
                by_rate[rate].extend(s - d for d, s in zip(engines["dense"], engines["sparse"]))
            summary = []
            for rate, values in sorted(by_rate.items()):
                summary.append({"input_spike_rate": rate, "paired_measurements": len(values),
                                "delta_cycles_median": statistics.median(values),
                                "delta_cycles_min": min(values), "delta_cycles_max": max(values),
                                "sparse_faster": sum(value < 0 for value in values),
                                "dense_faster": sum(value > 0 for value in values)})
            faster = [row for row in summary if row["delta_cycles_max"] < 0]
            slower = [row for row in summary if row["delta_cycles_min"] > 0]
            brackets = [[low["input_spike_rate"], next(high["input_spike_rate"] for high in slower
                                                       if high["input_spike_rate"] > low["input_spike_rate"])]
                        for low in faster if any(high["input_spike_rate"] > low["input_spike_rate"] for high in slower)]
            audited["final_crossover"] = {"closest_measured_bracket": min(brackets, key=lambda x: x[1] - x[0]) if brackets else None,
                                           "rates": summary, "mixed_sign_rates": [row for row in summary
                                                                                if row["sparse_faster"] and row["dense_faster"]]}
            assert audited["final_crossover"]["closest_measured_bracket"] == [0.975, 0.98]
    main = pd.DataFrame(audited_records(project / "results"))
    manifest = json.loads((project / "vectors.json").read_text())["firmware_selftest"]["cases"]
    names = [case["name"] for case in manifest if case["name"].startswith("mnist-")]
    grouped = main.groupby(["case", "engine"])["cycles"].median().unstack()
    stm_frames = []
    for folder in ("stm32_board_results", "stm32_three_engine_results", "stm32_crossover_results"):
        frame = pd.read_csv(project.parent / "stm32_reference" / folder / "cycles.csv")
        stm_frames.append(frame[frame["Case"].isin(names) & frame["Engine"].isin(["dense", "sparse"])])
    stm = pd.concat(stm_frames, ignore_index=True).groupby(["Case", "Engine"])["Cycles"].median().unstack()
    assert not stm.isna().any().any()
    rate = statistics.mean(case["input_spike_rate"] for case in manifest if case["name"].startswith("mnist-"))
    audited["mnist_summary"] = {
        "samples": len(names), "input_spike_rate_mean": rate,
        "esp32_median_cycles": {engine: statistics.median(grouped.loc[names, engine]) for engine in ("dense", "sparse")},
        "stm32_median_cycles": {engine: statistics.median(stm.loc[names, engine]) for engine in ("dense", "sparse")},
        "sparse_faster_samples": int((grouped.loc[names, "sparse"] < grouped.loc[names, "dense"]).sum()),
        "stale_summary_bracket": [0.95, 0.99], "superseded_by_refinement": True,
    }
    return audited


def audited_records(results):
    records = []
    for path in sorted(results.glob("serial_run_*.log")):
        for line in path.read_text(encoding="ascii").splitlines():
            match = re.fullmatch(r"(\S+) (dense|sparse) PASS cycles=(\d+) hash=\d+", line)
            if match:
                records.append({"case": match[1], "engine": match[2], "cycles": int(match[3])})
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mnist", type=Path, required=True)
    args = parser.parse_args()
    audit = audit_mnist(args.mnist)
    (args.root / "mnist_raw_log_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    rows = []
    mnist = audit["mnist_summary"]
    rows.append({"dataset": "MNIST", "samples": mnist["samples"], "rounds": 6,
                 "input_spike_rate_mean": mnist["input_spike_rate_mean"],
                 "esp32_clock_hz": 240000000, "stm32_clock_hz": 168000000,
                 "esp32_dense_median_cycles": mnist["esp32_median_cycles"]["dense"],
                 "esp32_sparse_median_cycles": mnist["esp32_median_cycles"]["sparse"],
                 "stm32_dense_median_cycles": mnist["stm32_median_cycles"]["dense"],
                 "stm32_sparse_median_cycles": mnist["stm32_median_cycles"]["sparse"],
                 "verified_output_checks": mnist["samples"] * 6 * 2,
                 "esp32_ann_measured": False})
    for name in ("shd", "nmnist"):
        summary = json.loads((args.root / "projects" / name / "results" / "summary.json").read_text())
        rows.append({"dataset": "N-MNIST" if name == "nmnist" else summary["dataset"].upper(), "samples": summary["samples"], "rounds": summary["rounds"],
                     "input_spike_rate_mean": summary["sample_input_rate_mean"],
                     "esp32_clock_hz": 240000000, "stm32_clock_hz": 168000000,
                     "esp32_dense_median_cycles": summary["median_cycles_over_all_sample_medians"]["dense"],
                     "esp32_sparse_median_cycles": summary["median_cycles_over_all_sample_medians"]["sparse"],
                     "stm32_dense_median_cycles": summary["stm32_median_cycles_over_all_sample_medians"]["dense"],
                     "stm32_sparse_median_cycles": summary["stm32_median_cycles_over_all_sample_medians"]["sparse"],
                     "verified_output_checks": summary["verified_output_checks"],
                     "esp32_ann_measured": summary["esp32_ann_measured"]})
    for row in rows:
        for board in ("esp32", "stm32"):
            for engine in ("dense", "sparse"):
                clock = row[f"{board}_clock_hz"]
                row[f"{board}_{engine}_median_ms"] = row[f"{board}_{engine}_median_cycles"] / clock * 1000
        row["esp32_sparse_speedup_vs_dense"] = row["esp32_dense_median_cycles"] / row["esp32_sparse_median_cycles"]
        row["stm32_sparse_speedup_vs_dense"] = row["stm32_dense_median_cycles"] / row["stm32_sparse_median_cycles"]
        row["esp32_over_stm32_dense_cycles"] = row["esp32_dense_median_cycles"] / row["stm32_dense_median_cycles"]
        row["esp32_over_stm32_sparse_cycles"] = row["esp32_sparse_median_cycles"] / row["stm32_sparse_median_cycles"]
        row["esp32_over_stm32_dense_latency"] = row["esp32_dense_median_ms"] / row["stm32_dense_median_ms"]
        row["esp32_over_stm32_sparse_latency"] = row["esp32_sparse_median_ms"] / row["stm32_sparse_median_ms"]
    with (args.root / "cross_architecture_summary.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(audit["mnist_summary"], indent=2))
    print(json.dumps(audit["final_crossover"]["closest_measured_bracket"], indent=2))
    for row in rows:
        print(row["dataset"], "ESP32 dense/sparse ms", round(row["esp32_dense_median_ms"], 3), round(row["esp32_sparse_median_ms"], 3),
              "ESP32/STM32 sparse cycles", round(row["esp32_over_stm32_sparse_cycles"], 3),
              "ESP32/STM32 sparse latency", round(row["esp32_over_stm32_sparse_latency"], 3))


if __name__ == "__main__":
    main()
