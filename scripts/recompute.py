"""Recompute ESP32-S3 A2 and A5 results from the supplied evidence."""

import csv
from collections import defaultdict
from itertools import permutations
from pathlib import Path
from statistics import median


DATA = Path(__file__).resolve().parents[1] / "data"
SAMPLE_COUNTS = {"mnist": 16, "shd": 20, "nmnist": 20}
ENGINES = "ABC"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_a2(dataset, sample_count):
    path = DATA / "a2" / f"abc_{dataset}_serial.log"
    groups = defaultdict(list)
    orders = defaultdict(set)
    samples = defaultdict(set)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("A2_ROW "):
            continue
        row = dict(part.split("=", 1) for part in line.split()[1:])
        sample, round_id = row["sample"], int(row["round"])
        require(row["dataset"] == dataset and row["status"] == "PASS", line)
        require(int(row["cycles"]) > 0 and 0 <= round_id < 6, line)
        groups[sample, round_id].append(row)
        orders[round_id].add(row["order"])
        samples[sample].add(round_id)

    require(len(samples) == sample_count, f"{dataset}: sample count")
    require(
        all(len(values) == 1 for values in orders.values())
        and {next(iter(values)) for values in orders.values()}
        == {"".join(order) for order in permutations(ENGINES)},
        f"{dataset}: incomplete order permutations",
    )
    ratios = []
    sparse_faster_than_ann = 0
    for sample, rounds in samples.items():
        require(rounds == set(range(6)), f"{sample}: missing round")
        cycles = {engine: [] for engine in ENGINES}
        snn_hashes = set()
        for round_id in sorted(rounds):
            rows = groups[sample, round_id]
            order = "".join(row["engine"] for row in rows)
            require(order in orders[round_id], f"{sample}: invalid execution order")
            for row in rows:
                engine = row["engine"]
                cycles[engine].append(int(row["cycles"]))
                if engine in "BC":
                    snn_hashes.add(row["hash"])
        require(len(snn_hashes) == 1, f"{sample}: unstable or mismatched B/C hash")
        ann, dense, sparse = (median(cycles[engine]) for engine in ENGINES)
        ratios.append(sparse / dense)
        sparse_faster_than_ann += sparse < ann
    ratio = median(ratios)
    return ratio, sparse_faster_than_ann


def read_a5():
    groups = defaultdict(list)
    with (DATA / "a5" / "a5_microkernel_esp32.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["kernel"] == "K2_C_cells":
                key = row["dataset"], int(row["level"]), int(row["cells"]), row["layout"]
                groups[key].append(int(row["cycles"]))

    cells = defaultdict(list)
    for (dataset, level, count, _), cycles in groups.items():
        cells[dataset, level, count].append(median(cycles))
    largest = defaultdict(float)
    for (dataset, _, _), values in cells.items():
        if len(values) >= 2:
            largest[dataset] = max(largest[dataset], max(values) / min(values))
    require(set(largest) == set(SAMPLE_COUNTS), "missing dataset or comparable layouts")
    return largest


def main():
    print("dataset | samples | median C/B | 1 / median C/B | C faster than A")
    for dataset, sample_count in SAMPLE_COUNTS.items():
        ratio, faster = read_a2(dataset, sample_count)
        print(f"{dataset} | {sample_count} | {ratio:.4f} | {1 / ratio:.2f}x | {faster}/{sample_count}")
    print("\nA5 K2: largest max/min layout cost ratio at the same cell count")
    for dataset, ratio in read_a5().items():
        print(f"{dataset} | {ratio:.2f}x")


if __name__ == "__main__":
    main()
