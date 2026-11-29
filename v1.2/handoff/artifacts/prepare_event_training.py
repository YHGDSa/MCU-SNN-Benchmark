import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from profile_event_datasets import nmnist_records, shd_records


SPECS = {
    "shd": {
        "steps": 25, "window_seconds": 1.4, "channels": 700, "classes": 20,
        "count": {"train": 8156, "test": 2264},
        "md5": {"train": "d47c9825dee33347913e8ce0f2be08b0", "test": "3062a80ec0c5719404d5b02e166543b1"},
    },
    "nmnist": {
        "steps": 25, "window_seconds": 0.35, "channels": 2312, "classes": 10,
        "count": {"train": 60000, "test": 10000},
        "md5": {"train": "20959b8e626244a1b502305a9e6e2031", "test": "69ca8762b2fe404d9b9bad1103e97832"},
    },
}


def verify_archive(path, expected):
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"Publisher MD5 does not match {path}")


def prepare(name, split, archive, output, work):
    spec = SPECS[name]
    expected = spec["md5"][split]
    verify_archive(archive, expected)
    count = spec["count"][split]
    steps, channels, window = spec["steps"], spec["channels"], spec["window_seconds"]
    records = shd_records(archive, work, split) if name == "shd" else nmnist_records(archive, split)
    events = 0
    last_event = 0.0
    with TemporaryDirectory(dir=work) as temp:
        temp = Path(temp)
        labels = np.empty(count, dtype=np.uint8)
        raster_path = temp / f"{split}_rasters.npy"
        counts_path = temp / f"{split}_counts.npy"
        rasters = np.lib.format.open_memmap(
            raster_path, mode="w+", dtype=np.uint8, shape=(count, steps, (channels + 7) // 8)
        )
        counts = np.lib.format.open_memmap(
            counts_path, mode="w+", dtype=np.uint8, shape=(count, channels)
        )
        raster = np.zeros((steps, channels), dtype=np.uint8)
        for i, (_, label, times, units) in enumerate(records):
            if (times.shape != units.shape or np.any(~np.isfinite(times)) or np.any(times < 0)
                    or np.any((units < 0) | (units >= channels)) or not 0 <= label < spec["classes"]):
                raise ValueError(f"Invalid event or label in {name} {split} sample {i}")
            events += len(times)
            last_event = max(last_event, float(times.max(initial=0)))
            if last_event >= window:
                raise ValueError(f"{name} {split} extends beyond the fixed {window}s window")
            bins = np.minimum((times * (steps / window)).astype(np.int64), steps - 1)
            raster.fill(0)
            raster[bins, units] = 1
            rasters[i] = np.packbits(raster, axis=1, bitorder="little")
            counts[i] = raster.sum(axis=0)
            labels[i] = label
            if (i + 1) % 10000 == 0:
                print(f"{name} {split}: encoded {i + 1:,} samples", flush=True)
        if i + 1 != count:
            raise ValueError(f"Sample count mismatch for {name} {split}")
        rasters.flush()
        counts.flush()
        del rasters, counts
        labels_path = temp / f"{split}_labels.npy"
        np.save(labels_path, labels, allow_pickle=False)
        output.mkdir(parents=True, exist_ok=True)
        for path in (raster_path, counts_path, labels_path):
            path.replace(output / path.name)
    metadata = {
        "dataset": name, "split": split, "samples": count, "raw_events": events,
        "steps": steps, "window_seconds": window, "channels": channels, "classes": spec["classes"],
        "last_event_seconds": last_event, "source_md5": expected,
        "representation": "Binary time/channel cell occupancy, packed little-endian within each byte",
    }
    (output / f"{split}_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{name} {split}: {count:,} samples ready; {events:,} events", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Create SHD/N-MNIST binary raster caches for training.")
    parser.add_argument("dataset", choices=tuple(SPECS))
    parser.add_argument("split", choices=("train", "test"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    prepare(args.dataset, args.split, args.archive, args.output, args.work)


if __name__ == "__main__":
    main()
