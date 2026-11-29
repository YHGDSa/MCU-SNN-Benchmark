import argparse
import csv
import gzip
import hashlib
import json
import shutil
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from tempfile import TemporaryFile
from zipfile import ZipFile

import numpy as np


BINS = (25, 50, 100)


def shd_records(path, work, split="test"):
    import h5py

    with ExitStack() as stack:
        plain = stack.enter_context(TemporaryFile(dir=work))
        if path.suffix.lower() == ".zip":
            zipped = stack.enter_context(ZipFile(path))
            members = [name for name in zipped.namelist() if PurePosixPath(name).name == f"shd_{split}.h5"]
            if len(members) != 1:
                raise ValueError(f"Expected one shd_{split}.h5 member in the SHD archive")
            packed = stack.enter_context(zipped.open(members[0]))
        else:
            packed = stack.enter_context(gzip.open(path, "rb"))
        shutil.copyfileobj(packed, plain)
        plain.seek(0)
        with h5py.File(plain, "r") as data:
            times, units, labels = data["spikes/times"], data["spikes/units"], data["labels"]
            expected = {"train": 8156, "test": 2264}[split]
            if not len(times) == len(units) == len(labels) == expected:
                raise ValueError(f"SHD archive does not contain the expected {expected:,} {split} samples")
            for i, label in enumerate(labels):
                yield str(i), int(label), np.asarray(times[i]), np.asarray(units[i], dtype=np.int64)


def parse_nmnist(payload):
    if len(payload) % 5:
        raise ValueError("Invalid 5-byte N-MNIST event stream")
    events = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 5).astype(np.int64)
    x, y, high, middle, low = events.T
    overflow = y == 240
    timestamps = ((high & 127) << 16) | (middle << 8) | low
    timestamps += np.cumsum(overflow) * 8192
    valid = ~overflow
    x, y = x[valid], y[valid]
    if np.any(x >= 34) or np.any(y >= 34):
        raise ValueError("N-MNIST coordinate outside the sensor bounds")
    units = ((high[valid] >> 7) * 34 + y) * 34 + x
    return timestamps[valid] * 1e-6, units


def nmnist_records(path, split="test"):
    with ZipFile(path) as data:
        files = [
            name for name in data.namelist()
            if name.endswith(".bin") and PurePosixPath(name).parent.name in "0123456789"
            and len(PurePosixPath(name).parent.name) == 1 and "__MACOSX" not in name
        ]
        expected = {"train": 60000, "test": 10000}[split]
        if len(files) != expected or len(set(files)) != expected:
            raise ValueError(f"N-MNIST archive has {len(files):,} {split} examples, expected {expected:,}")
        for name in sorted(files):
            label = int(PurePosixPath(name).parent.name)
            times, units = parse_nmnist(data.read(name))
            yield name, label, times, units


def summarize_column(values):
    quantiles = np.quantile(values, [0, 0.05, 0.50, 0.95, 1])
    return {"min": float(quantiles[0]), "p05": float(quantiles[1]), "median": float(quantiles[2]),
            "p95": float(quantiles[3]), "max": float(quantiles[4]), "mean": float(np.mean(values))}


def profile(name, archive, records, window, channels, output):
    rows = []
    for identifier, label, times, units in records:
        if times.shape != units.shape or not np.all(np.isfinite(times)) or np.any(times < 0):
            raise ValueError(f"Invalid timestamps in {name} sample {identifier}")
        if np.any((units < 0) | (units >= channels)):
            raise ValueError(f"Invalid channel in {name} sample {identifier}")
        keep = times < window
        row = {
            "sample": identifier, "label": label, "raw_events": len(times),
            "last_event_s": float(times.max(initial=0)),
            "events_outside_window": int((~keep).sum()),
        }
        valid_times, valid_units = times[keep], units[keep]
        for steps in BINS:
            bin_ids = np.minimum((valid_times * (steps / window)).astype(np.int64), steps - 1)
            occupied = np.unique(bin_ids * channels + valid_units).size
            row[f"occupied_T{steps}"] = occupied
            row[f"s_T{steps}"] = occupied / channels
            row[f"r_T{steps}"] = occupied / (steps * channels)
        rows.append(row)
    with (output / f"{name}_test_samples.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    summary = {
        "dataset": name, "split": "official test", "samples": len(rows), "channels": channels,
        "window_seconds": window, "source_sha256": digest.hexdigest(),
        "binning": "Equal bins from zero to fixed window end, binary presence per time bin and channel",
        "lost_events_outside_window": sum(row["events_outside_window"] for row in rows),
        "raw_events": summarize_column([row["raw_events"] for row in rows]),
        "last_event_s": summarize_column([row["last_event_s"] for row in rows]),
        "time_bins": {},
    }
    for steps in BINS:
        s = np.array([row[f"s_T{steps}"] for row in rows])
        r = np.array([row[f"r_T{steps}"] for row in rows])
        np.testing.assert_allclose(r * steps, s, rtol=1e-12)
        occupied = sum(row[f"occupied_T{steps}"] for row in rows)
        in_window = sum(row["raw_events"] - row["events_outside_window"] for row in rows)
        summary["time_bins"][steps] = {
            "bin_width_seconds": window / steps,
            "s_occupied_cells_per_channel": summarize_column(s),
            "r_occupied_fraction": summarize_column(r),
            "merged_events_fraction": 1 - occupied / in_window,
            "fraction_of_samples_below_project_heuristic_s_0_77": float(np.mean(s < 0.77)),
        }
    (output / f"{name}_test_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description="Measure SHD and N-MNIST event sparsity.")
    parser.add_argument("output", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--shd", type=Path)
    parser.add_argument("--nmnist", type=Path)
    args = parser.parse_args()
    if not (args.shd or args.nmnist):
        parser.error("Supply at least one dataset archive")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.shd:
        profile("shd", args.shd, shd_records(args.shd, args.work), 1.4, 700, args.output)
    if args.nmnist:
        profile("nmnist", args.nmnist, nmnist_records(args.nmnist), 0.35, 34 * 34 * 2, args.output)


if __name__ == "__main__":
    main()
