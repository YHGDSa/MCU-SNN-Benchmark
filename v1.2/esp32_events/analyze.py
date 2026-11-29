import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

import pandas as pd


def parse_logs(project, manifest):
    rows = []
    orders = []
    expected = {case["name"]: case["hash"] for case in manifest["firmware_selftest"]["cases"]}
    pattern = re.compile(r"^(\S+) (dense|sparse) (PASS|FAIL) cycles=(\d+) hash=(\d+)$")
    for trial, path in enumerate(sorted((project / "results").glob("serial_run_*.log")), 1):
        lines = path.read_text(encoding="ascii").splitlines()
        clock = int(re.fullmatch(r"SNN_SELFTEST clock_hz=(\d+)", lines[0]).group(1))
        assert clock == 240000000, (path, clock)
        orders.append(re.fullmatch(r"SNN_ORDER first=(dense|sparse)", lines[1]).group(1))
        assert lines[-1] == "SELFTEST PASS", path
        seen = set()
        for line in lines[2:-1]:
            match = pattern.fullmatch(line)
            assert match, (path, line)
            name, engine, status, cycles, digest = match.groups()
            assert status == "PASS" and int(digest) == expected[name], (path, line)
            assert int(cycles) > 0
            key = (name, engine)
            assert key not in seen, (path, key)
            seen.add(key)
            rows.append({"Trial": trial, "RunFirst": orders[-1], "Case": name, "Engine": engine,
                         "ClockHz": clock, "Cycles": int(cycles), "Microseconds": int(cycles) * 1e6 / clock})
        assert seen == {(name, engine) for name in expected for engine in ("dense", "sparse")}, path
    assert len(rows) == 240 and len(set(orders)) == 2
    raw = pd.DataFrame(rows)
    exported = pd.read_csv(project / "results" / "cycles.csv")
    keys = ["Trial", "Case", "Engine"]
    checked = raw.merge(exported[keys + ["ClockHz", "Cycles"]], on=keys, suffixes=("_raw", "_csv"),
                        validate="one_to_one")
    assert len(checked) == len(raw) == len(exported)
    assert (checked["ClockHz_raw"] == checked["ClockHz_csv"]).all()
    assert (checked["Cycles_raw"] == checked["Cycles_csv"]).all()
    assert raw.sort_values(keys)["RunFirst"].tolist() == exported.sort_values(keys)["RunFirst"].tolist()
    return raw, orders


def summarize(project, artifacts):
    manifest = json.loads((project / "vectors.json").read_text(encoding="utf-8"))
    dataset = manifest["dataset"].lower().replace("-", "")
    raw, orders = parse_logs(project, manifest)
    grouped = raw.groupby(["Case", "Engine"])["Cycles"]
    summary = grouped.agg(["median", "min", "max", "count"]).reset_index()
    assert (summary["count"] == 6).all()
    wide = summary.pivot(index="Case", columns="Engine", values="median")
    wide.columns = [f"{engine}_median_cycles" for engine in wide.columns]
    wide = wide.reset_index()
    cases = pd.DataFrame(manifest["firmware_selftest"]["cases"])
    cases = cases.merge(wide, left_on="name", right_on="Case", validate="one_to_one").drop(columns="Case")
    cases["sparse_speedup_vs_dense"] = cases["dense_median_cycles"] / cases["sparse_median_cycles"]
    cases["sparse_faster_pairs"] = cases["sparse_median_cycles"] < cases["dense_median_cycles"]

    prior = pd.read_csv(artifacts / f"stm32_{dataset}_results" / "cycles.csv")
    prior = prior[prior["Engine"].isin(["dense", "sparse"])]
    prior_summary = prior.groupby(["Case", "Engine"])["Cycles"].median().unstack()
    prior_summary.columns = [f"stm32_{engine}_median_cycles" for engine in prior_summary.columns]
    cases = cases.merge(prior_summary, left_on="name", right_index=True, validate="one_to_one")
    prior_samples = pd.read_csv(artifacts / f"stm32_{dataset}_results" / "summary.csv")
    prior_samples = prior_samples[["name", "ann_prediction", "ann_median_cycles"]]
    cases = cases.merge(prior_samples, on="name", validate="one_to_one")
    cases["esp32_over_stm32_dense_cycles"] = cases["dense_median_cycles"] / cases["stm32_dense_median_cycles"]
    cases["esp32_over_stm32_sparse_cycles"] = cases["sparse_median_cycles"] / cases["stm32_sparse_median_cycles"]
    cases.to_csv(project / "results" / "samples.csv", index=False)

    medians = {engine: float(statistics.median(summary.loc[summary["Engine"] == engine, "median"]))
               for engine in ("dense", "sparse")}
    result = {
        "target": "ESP32-S3", "dataset": manifest["dataset"], "clock_hz": 240000000,
        "device_mac": "<board-mac>", "samples": len(cases), "rounds": 6,
        "engines": ["dense", "sparse"], "verified_output_checks": len(raw),
        "all_hashes_match_stm32_and_native_c": True,
        "run_start_engines": orders,
        "timing_scope": "C kernel only; includes all hidden spike writes; excludes raster copy, digest and UART",
        "interrupts_disabled_during_timing": False,
        "execution_memory": "Internal Flash through I-cache; board PSRAM present but disabled in this build",
        "toolchain": "Xtensa GCC 8.4.0, Arduino-ESP32 2.0.17, -O2",
        "input_rate_definition": "Mean binary occupied channel-time cells / (T*channels)",
        "sample_input_rate_mean": float(cases["input_spike_rate"].mean()),
        "sample_input_rate_min": float(cases["input_spike_rate"].min()),
        "sample_input_rate_max": float(cases["input_spike_rate"].max()),
        "median_cycles_over_all_sample_medians": medians,
        "median_ms_over_all_sample_medians": {engine: cycles / 240000 for engine, cycles in medians.items()},
        "sparse_faster_than_dense_samples": int(cases["sparse_faster_pairs"].sum()),
        "sparse_speedup_median": float(cases["sparse_speedup_vs_dense"].median()),
        "selected_sample_snn_accuracy": float((cases["snn_prediction"] == cases["label"]).mean()),
        "selected_sample_stm32_ann_accuracy": float((cases["ann_prediction"] == cases["label"]).mean()),
        "selected_sample_snn_ann_top1_agreement": float((cases["snn_prediction"] == cases["ann_prediction"]).mean()),
        "esp32_ann_measured": False,
        "paired_sparse_minus_dense_cycles_median": float((cases["sparse_median_cycles"] - cases["dense_median_cycles"]).median()),
        "stm32_reference": "Same 20 selected test samples and 6 existing rounds; cycles paired by case name",
        "stm32_median_cycles_over_all_sample_medians": {
            engine: float(statistics.median(cases[f"stm32_{engine}_median_cycles"])) for engine in ("dense", "sparse")
        },
        "firmware_sha256": __import__("hashlib").sha256((project / "firmware" / "firmware.bin").read_bytes()).hexdigest(),
    }
    (project / "results" / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args()
    for name in ("shd", "nmnist"):
        summarize(args.root / "projects" / name, args.artifacts)


if __name__ == "__main__":
    main()
