#!/usr/bin/env python3
"""Unified capture, validation and timing-hygiene tool for the 2026-11-27 images.

This script does not flash.  It verifies that the image currently on the board
matches the built image (when the probe/readback path is available), resets the
board, captures raw serial bytes, validates row counts / hashes / rounds /
ordering, and reports round-to-round ranges, predecessor strata and paired
bootstrap confidence intervals.

Examples
--------
  python capture_board.py capture --image shd_a2_hygiene --port COM8 \
      --expected-mac <board-mac> --out captures/shd_a2_hygiene
  python capture_board.py capture --image shd_a4_hygiene --port COM8 \
      --out captures/shd_a4_hygiene
  python capture_board.py capture --image stm32_rq5_portable --port COM5 \
      --openocd "<local-path>" \
      --out captures/stm32_rq5_portable
  python capture_board.py compare --left captures/shd_rq5_flash/capture.json \
      --right captures/shd_rq5_dram/capture.json --pair-key sample \
      --out captures/rq5_flash_vs_dram.json
  python capture_board.py manifest --out CAPTURES_MANIFEST.json

`--allow-overwrite` is required to replace an existing capture directory or
report.  Raw logs are never silently overwritten.
"""
import argparse
import csv
import hashlib
import json
import math
import random
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _package_root():
    for cand in (HERE.parent, HERE.parents[1], HERE.parents[2], HERE.parents[3]):
        if (cand / '05_Firmware').is_dir():
            return cand
    return HERE.parents[3]


ROOT = _package_root()
BUILD = HERE / "build"
if not (BUILD / "shd_a2_hygiene" / "include").is_dir():
    for cand in (ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-27/build",
                 ROOT / "05_Firmware/source/stm32_rq5_portable/board_runs_2026-11-27/build"):
        if (cand / "shd_a2_hygiene" / "include").is_dir():
            BUILD = cand
            break
FIRMWARE_MANIFEST = HERE / "FIRMWARE_MANIFEST.json"
CAPTURES = HERE / "captures"
if not CAPTURES.is_dir():
    CAPTURES = ROOT / "04_Data/board_runs_2026-11-27/captures"
sys.path.insert(0, str(HERE.parent))
from report_guard import guard_paths  # noqa: E402

try:
    import serial  # type: ignore
except Exception:  # pragma: no cover - reported at runtime
    serial = None

IMAGE_CONFIG = {
    "shd_a2_hygiene": {"platform": "esp32", "kind": "a2", "ready": "A2_ABC_READY"},
    "shd_a4_hygiene": {"platform": "esp32", "kind": "a4", "ready": "A4_READY"},
    "shd_rq5_flash": {"platform": "esp32", "kind": "a5", "ready": "A5_MICRO_READY"},
    "shd_rq5_dram": {"platform": "esp32", "kind": "a5", "ready": "A5_MICRO_READY"},
    "stm32_rq5_portable": {"platform": "stm32", "kind": "stm32", "ready": None},
    "stm32_rq5_xcube": {"platform": "stm32", "kind": "stm32", "ready": None},
}

ORDERS_A2 = ["ABC", "CBA", "BAC", "CAB", "ACB", "BCA"]
EXPECTED_ROWS = {
    "a2_samples": 20,
    "a2_rounds": 6,
    "a4_cases": 80,
    "a5_levels": 10,
    "a5_layouts": 3,
    "a5_real_samples": 3,
    "a5_ann_samples": 3,
    "stm32_samples": 20,
    "stm32_rounds": 6,
}

A2_START_RE = re.compile(r"^A2_START dataset=(\S+) clock_hz=(\d+) samples=(\d+) rounds=(\d+) engines=(\S+)$")
A2_SINGLE_START_RE = re.compile(r"^A2_SINGLE_START dataset=(\S+) engine=([ABC]) samples=(\d+) rounds=(\d+)$")
A2_ROW_RE = re.compile(
    r"^A2_ROW dataset=(\S+) round=(\d+) order=(\S+) sample=(\S+) engine=([ABC]) "
    r"status=(PASS|FAIL) cycles=(\d+) hash=(\d+) input_hash=(\d+)$"
)
A2_SUM_RE = re.compile(r"^A2_SUMMARY dataset=(\S+) status=(PASS|FAIL) checks=(\d+)/(\d+)$")
A2_SINGLE_SUM_RE = re.compile(r"^A2_SINGLE_SUMMARY dataset=(\S+) engine=([ABC]) status=(PASS|FAIL) rows=(\d+)$")

A4_START_RE = re.compile(r"^A4_START dataset=(\S+) clock_hz=(\d+) cases=(\d+) rounds=(\d+)$")
A4_ROW_RE = re.compile(
    r"^A4_ROW dataset=(\S+) T=(\d+) sample=(\d+) round=(\d+) order=(\S+) engine=([ABC]) "
    r"cycles=(\d+) hash=(\d+)(?: input_hash=(\d+))? match=(PASS|FAIL) expected=(PASS|FAIL)$"
)
A4_SUM_RE = re.compile(r"^A4_SUMMARY dataset=(\S+) status=(PASS|FAIL) rows=(\d+)$")

A5_START_RE = re.compile(r"^A5_START dataset=(\S+) clock_hz=(\d+) levels=(\d+) layouts=(\d+) rounds=(\d+)$")
A5_ROW_RE = re.compile(
    r"^A5_ROW dataset=(\S+) kernel=(\S+) round=(\d+) order=(\S+) level=(-?\d+) layout=(-?\d+) "
    r"sample=(\d+) cells=(\d+) nonzero=(\d+) hidden=(\d+) cycles=(\d+) hash=(\d+)$"
)
A5_SUM_RE = re.compile(r"^A5_SUMMARY dataset=(\S+) status=(PASS|FAIL) rows=(\d+)$")

RQ5_START_RE = re.compile(r"^RQ5_START platform=(\S+) engine=(\S+) samples=(\d+) rounds=(\d+)$")
RQ5_ROW_RE = re.compile(
    r"^RQ5_ROW platform=(\S+) engine=(\S+) sample=(\d+) round=(\d+) cycles=(\d+)"
    r"(?: ok=(\d+))?(?: hash=(\d+))?$"
)
RQ5_SUM_RE = re.compile(r"^RQ5_SUMMARY platform=(\S+) engine=(\S+) status=(PASS|FAIL)$")


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def median(values):
    return statistics.median(values) if values else None


def pct(value, base):
    if base in (None, 0):
        return None
    return (value / base - 1.0) * 100.0


def load_manifest_image(name):
    data = json.loads(FIRMWARE_MANIFEST.read_text(encoding="utf-8"))
    for image in data["images"]:
        if image["name"] == name:
            return data, image
    raise SystemExit(f"image {name!r} not found in {FIRMWARE_MANIFEST}")


def firmware_info(name):
    data, image = load_manifest_image(name)
    bin_path = ROOT / image["bin"]
    if not bin_path.is_file():
        raise SystemExit(f"missing built firmware: {bin_path}")
    actual = sha256(bin_path)
    expected = image.get("bin_sha256")
    return {
        "manifest": FIRMWARE_MANIFEST.relative_to(ROOT).as_posix(),
        "manifest_sha256": sha256(FIRMWARE_MANIFEST),
        "image": name,
        "platform": image.get("platform"),
        "bin": image["bin"],
        "bin_bytes": bin_path.stat().st_size,
        "bin_sha256": actual,
        "manifest_bin_sha256": expected,
        "sha_match": actual == expected,
        "elf": image.get("elf"),
        "elf_sha256": image.get("elf_sha256"),
        "source_sha256": image.get("source_sha256") or image.get("sources"),
        "symbols": image.get("symbols"),
        "build_report": image.get("build_report"),
    }


def parse_int_array(path, name):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"\b{re.escape(name)}\s*(?:\[[^\]]*\])?\s*=\s*\{{(.*?)\}}\s*;", text, re.S)
    if not m:
        raise SystemExit(f"cannot parse {name} from {path}")
    vals = []
    for token in re.findall(r"-?\d+[uUlL]*", m.group(1)):
        vals.append(int(token.rstrip("uUlL")))
    return vals


def parse_define(path, name):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"^\s*#define\s+{re.escape(name)}\s+(\d+)", text, re.M)
    if not m:
        raise SystemExit(f"cannot parse #define {name} from {path}")
    return int(m.group(1))


def parse_strings(path, name):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"\b{re.escape(name)}\s*(?:\[[^\]]*\])?\s*=\s*\{{(.*?)\}}\s*;", text, re.S)
    if not m:
        raise SystemExit(f"cannot parse {name} from {path}")
    return re.findall(r'"([^"]*)"', m.group(1))


def load_context(image, kind):
    inc = BUILD / image / "include"
    ctx = {}
    if kind in ("a2", "a4"):
        ctx["ann_hashes"] = parse_int_array(inc / "ann_real_vectors.h", "ann_real_hashes")
        ctx["ann_input_hashes"] = parse_int_array(inc / "ann_real_vectors.h", "ann_real_input_hashes")
        ctx["ann_names"] = parse_strings(inc / "ann_real_vectors.h", "ann_real_names")
    if kind == "a2":
        ctx["snn_hashes"] = parse_int_array(inc / "snn_golden.h", "golden_hashes")
        ctx["snn_names"] = parse_strings(inc / "snn_golden.h", "golden_names")
    elif kind == "a4":
        ctx["a4_steps"] = parse_int_array(inc / "a4_vectors.h", "a4_steps")
        ctx["a4_sample_index"] = parse_int_array(inc / "a4_vectors.h", "a4_sample_index")
        ctx["a4_expected_hash"] = parse_int_array(inc / "a4_vectors.h", "a4_expected_hash")
        ctx["a4_cases"] = [(T, s) for T, s in zip(ctx["a4_steps"], ctx["a4_sample_index"])]
    elif kind == "a5":
        ctx["snn_hashes"] = parse_int_array(inc / "snn_golden.h", "golden_hashes")
        ctx["ann_hashes"] = parse_int_array(inc / "ann_real_vectors.h", "ann_real_hashes")
        ctx["levels"] = parse_define(inc / "a5_rasters.h", "A5_LEVEL_COUNT")
        ctx["layouts"] = parse_define(inc / "a5_rasters.h", "A5_LAYOUTS")
        ctx["real_samples"] = parse_define(inc / "a5_rasters.h", "A5_REAL_SAMPLES")
        ctx["ann_samples"] = parse_define(inc / "a5_rasters.h", "A5_ANN_SAMPLES")
    elif kind == "stm32":
        vectors = ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/build/shd_ann/src/ann_vectors.c"
        if vectors.is_file():
            ctx["ann_output_hashes"] = parse_int_array(vectors, "ann_vector_output_hashes")
    return ctx


def parse_segment(kind, lines):
    start = None
    summary = None
    rows = []
    for line in lines:
        if kind == "a2_single":
            m = A2_SINGLE_START_RE.match(line)
            if m:
                start = {"dataset": m.group(1), "engine": m.group(2),
                         "samples": int(m.group(3)), "rounds": int(m.group(4))}
                rows, summary = [], None
                continue
            m = A2_ROW_RE.match(line)
            if m:
                rows.append({"dataset": m.group(1), "round": int(m.group(2)),
                             "order": m.group(3), "sample": m.group(4),
                             "engine": m.group(5), "status": m.group(6),
                             "cycles": int(m.group(7)), "hash": int(m.group(8)),
                             "input_hash": int(m.group(9))})
                continue
            m = A2_SINGLE_SUM_RE.match(line)
            if m:
                summary = {"dataset": m.group(1), "engine": m.group(2),
                           "status": m.group(3), "rows": int(m.group(4))}
            continue

        if kind == "a2":
            m = A2_START_RE.match(line)
            if m:
                start = {"dataset": m.group(1), "clock_hz": int(m.group(2)),
                         "samples": int(m.group(3)), "rounds": int(m.group(4)),
                         "engines": m.group(5)}
                rows, summary = [], None
                continue
            m = A2_ROW_RE.match(line)
            if m:
                rows.append({"dataset": m.group(1), "round": int(m.group(2)),
                             "order": m.group(3), "sample": m.group(4),
                             "engine": m.group(5), "status": m.group(6),
                             "cycles": int(m.group(7)), "hash": int(m.group(8)),
                             "input_hash": int(m.group(9))})
                continue
            m = A2_SUM_RE.match(line)
            if m:
                summary = {"dataset": m.group(1), "status": m.group(2),
                           "passed": int(m.group(3)), "total": int(m.group(4))}
            continue

        if kind == "a4":
            m = A4_START_RE.match(line)
            if m:
                start = {"dataset": m.group(1), "clock_hz": int(m.group(2)),
                         "cases": int(m.group(3)), "rounds": int(m.group(4))}
                rows, summary = [], None
                continue
            m = A4_ROW_RE.match(line)
            if m:
                rows.append({"dataset": m.group(1), "T": int(m.group(2)),
                             "sample": int(m.group(3)), "round": int(m.group(4)),
                             "order": m.group(5), "engine": m.group(6),
                             "cycles": int(m.group(7)), "hash": int(m.group(8)),
                             "input_hash": int(m.group(9)) if m.group(9) is not None else None,
                             "match": m.group(10), "expected": m.group(11)})
                continue
            m = A4_SUM_RE.match(line)
            if m:
                summary = {"dataset": m.group(1), "status": m.group(2), "rows": int(m.group(3))}
            continue

        if kind == "a5":
            m = A5_START_RE.match(line)
            if m:
                start = {"dataset": m.group(1), "clock_hz": int(m.group(2)),
                         "levels": int(m.group(3)), "layouts": int(m.group(4)),
                         "rounds": int(m.group(5))}
                rows, summary = [], None
                continue
            m = A5_ROW_RE.match(line)
            if m:
                rows.append({"dataset": m.group(1), "kernel": m.group(2),
                             "round": int(m.group(3)), "order": m.group(4),
                             "level": int(m.group(5)), "layout": int(m.group(6)),
                             "sample": int(m.group(7)), "cells": int(m.group(8)),
                             "nonzero": int(m.group(9)), "hidden": int(m.group(10)),
                             "cycles": int(m.group(11)), "hash": int(m.group(12))})
                continue
            m = A5_SUM_RE.match(line)
            if m:
                summary = {"dataset": m.group(1), "status": m.group(2), "rows": int(m.group(3))}
            continue

        if kind == "stm32":
            m = RQ5_START_RE.match(line)
            if m:
                start = {"platform": m.group(1), "engine": m.group(2),
                         "samples": int(m.group(3)), "rounds": int(m.group(4))}
                rows, summary = [], None
                continue
            m = RQ5_ROW_RE.match(line)
            if m:
                row = {"platform": m.group(1), "engine": m.group(2),
                       "sample": int(m.group(3)), "round": int(m.group(4)),
                       "cycles": int(m.group(5))}
                if m.group(6) is not None:
                    row["ok"] = int(m.group(6))
                if m.group(7) is not None:
                    row["hash"] = int(m.group(7))
                rows.append(row)
                continue
            m = RQ5_SUM_RE.match(line)
            if m:
                summary = {"platform": m.group(1), "engine": m.group(2), "status": m.group(3)}
    return {"start": start, "summary": summary, "rows": rows}


def add_check(checks, name, ok, detail=None):
    checks[name] = bool(ok)
    if detail is not None:
        checks[name + "_detail"] = detail


def validate_a2(segments, ctx, mode, boots):
    checks = {}
    names = ctx["snn_names"]
    n = len(names)
    segs = [s for s in segments if s["mode"] == mode]
    rows = [r for s in segs for r in s["parsed"]["rows"]]
    if mode == "independent":
        engines = Counter(s["parsed"]["start"]["engine"] for s in segs if s["parsed"]["start"])
        add_check(checks, "independent_engine_count",
                  len(segs) == 3 * boots and all(engines[e] == boots for e in "ABC"),
                  {"segments": len(segs), "engines": dict(engines)})
        add_check(checks, "independent_row_count", len(rows) == 3 * n * 6 * boots,
                  {"rows": len(rows), "expected": 3 * n * 6 * boots})
        ok = True
        details = []
        for s in segs:
            p = s["parsed"]
            engine = p["start"]["engine"] if p["start"] else None
            if not engine or p["summary"] is None:
                ok = False
                details.append(f"{s['label']}: missing start/summary")
                continue
            if p["summary"]["engine"] != engine or p["summary"]["status"] != "PASS":
                ok = False
                details.append(f"{s['label']}: summary {p['summary']}")
            if len(p["rows"]) != n * 6:
                ok = False
                details.append(f"{s['label']}: rows {len(p['rows'])} != {n * 6}")
            for rnd in range(6):
                seq = [r for r in p["rows"] if r["round"] == rnd]
                if [r["sample"] for r in seq] != names:
                    ok = False
                    details.append(f"{s['label']}: order round {rnd}")
                    break
                if any(r["engine"] != engine for r in seq):
                    ok = False
                    details.append(f"{s['label']}: engine mix round {rnd}")
                    break
        add_check(checks, "independent_structure", ok, details[:8])
        add_check(checks, "independent_status_pass", all(r["status"] == "PASS" for r in rows))
        hash_ok, hash_detail = check_a2_hashes(rows, ctx, names)
        add_check(checks, "independent_hashes", hash_ok, hash_detail[:8])
        return checks

    add_check(checks, "interleaved_row_count", len(rows) == n * 6 * 3 * boots,
              {"rows": len(rows), "expected": n * 6 * 3 * boots})
    ok = True
    details = []
    for s in segs:
        p = s["parsed"]
        if not p["start"] or p["summary"] is None:
            ok = False
            details.append(f"{s['label']}: missing start/summary")
            continue
        if p["start"]["samples"] != n or p["start"]["rounds"] != 6:
            ok = False
            details.append(f"{s['label']}: start {p['start']}")
        if p["summary"]["status"] != "PASS" or p["summary"]["passed"] != p["summary"]["total"]:
            ok = False
            details.append(f"{s['label']}: summary {p['summary']}")
        if len(p["rows"]) != n * 6 * 3:
            ok = False
            details.append(f"{s['label']}: rows {len(p['rows'])}")
        for rnd in range(6):
            for sample in names:
                seq = [r for r in p["rows"] if r["round"] == rnd and r["sample"] == sample]
                if [r["engine"] for r in seq] != list(ORDERS_A2[rnd]):
                    ok = False
                    details.append(f"{s['label']}: order r{rnd} {sample}")
                    break
                if any(r["order"] != ORDERS_A2[rnd] for r in seq):
                    ok = False
                    details.append(f"{s['label']}: order label r{rnd}")
                    break
    add_check(checks, "interleaved_structure", ok, details[:8])
    add_check(checks, "interleaved_status_pass", all(r["status"] == "PASS" for r in rows))
    hash_ok, hash_detail = check_a2_hashes(rows, ctx, names)
    add_check(checks, "interleaved_hashes", hash_ok, hash_detail[:8])
    return checks


def check_a2_hashes(rows, ctx, names):
    index = {name: i for i, name in enumerate(names)}
    bad = []
    for r in rows:
        i = index.get(r["sample"])
        if i is None:
            bad.append(f"unknown sample {r['sample']}")
            continue
        if r["engine"] == "A":
            if r["hash"] != ctx["ann_hashes"][i] or r["input_hash"] != ctx["ann_input_hashes"][i]:
                bad.append(f"A {r['sample']} hash/input")
        elif r["hash"] != ctx["snn_hashes"][i]:
            bad.append(f"{r['engine']} {r['sample']} hash")
    return not bad, bad


def validate_a4(segments, ctx, boots):
    checks = {}
    cases = ctx["a4_cases"]
    rows = [r for s in segments for r in s["parsed"]["rows"]]
    add_check(checks, "a4_row_count", len(rows) == 6 * len(cases) * 3 * boots,
              {"rows": len(rows), "expected": 6 * len(cases) * 3 * boots})
    ok = True
    details = []
    for s in segments:
        p = s["parsed"]
        if not p["start"] or p["summary"] is None:
            ok = False
            details.append(f"{s['label']}: missing start/summary")
            continue
        if p["start"]["cases"] != len(cases) or p["start"]["rounds"] != 6:
            ok = False
            details.append(f"{s['label']}: start {p['start']}")
        if p["summary"]["status"] != "PASS" or p["summary"]["rows"] != 6 * len(cases) * 3:
            ok = False
            details.append(f"{s['label']}: summary {p['summary']}")
        if len(p["rows"]) != 6 * len(cases) * 3:
            ok = False
            details.append(f"{s['label']}: rows {len(p['rows'])}")
        for rnd in range(6):
            order = "BC" if rnd % 2 == 0 else "CB"
            seq = [r for r in p["rows"] if r["round"] == rnd]
            if len(seq) != len(cases) * 3:
                ok = False
                details.append(f"{s['label']}: round {rnd} rows {len(seq)}")
                continue
            if any(r["order"] != order for r in seq):
                ok = False
                details.append(f"{s['label']}: round {rnd} order label")
            for ci, (T, sample) in enumerate(cases):
                case_rows = seq[ci * 3:(ci + 1) * 3]
                expected_engines = ["A"] + list(order)
                if [r["engine"] for r in case_rows] != expected_engines:
                    ok = False
                    details.append(f"{s['label']}: case {ci} engine sequence")
                    break
                if (case_rows[0]["T"], case_rows[0]["sample"]) != (T, sample):
                    ok = False
                    details.append(f"{s['label']}: case {ci} T/sample")
                    break
    add_check(checks, "a4_structure", ok, details[:8])
    add_check(checks, "a4_status_pass", all(r["match"] == "PASS" and r["expected"] == "PASS" for r in rows))
    bad = []
    for r in rows:
        ci = next((i for i, (T, s) in enumerate(cases) if T == r["T"] and s == r["sample"]), None)
        if ci is None:
            bad.append(f"unknown case T={r['T']} sample={r['sample']}")
            continue
        if r["engine"] == "A":
            if r["hash"] != ctx["ann_hashes"][r["sample"]]:
                bad.append(f"A sample {r['sample']}")
            if r.get("input_hash") is not None and r["input_hash"] != ctx["ann_input_hashes"][r["sample"]]:
                bad.append(f"A sample {r['sample']} input")
        elif r["hash"] != ctx["a4_expected_hash"][ci]:
            bad.append(f"{r['engine']} case {ci}")
    add_check(checks, "a4_hashes", not bad, bad[:8])
    by_key = defaultdict(set)
    for r in rows:
        by_key[(r["T"], r["sample"], r["engine"])].add(r["hash"])
    add_check(checks, "a4_hash_stable", all(len(v) == 1 for v in by_key.values()))
    by_bc = defaultdict(dict)
    for r in rows:
        if r["engine"] in "BC":
            by_bc[(r["T"], r["sample"], r["round"])][r["engine"]] = r["hash"]
    add_check(checks, "a4_bc_equal", all(v.get("B") == v.get("C") for v in by_bc.values()))
    return checks


def expected_a5_sequence(levels, layouts, real_samples, ann_samples):
    seq = ["K0_empty", "K1_C_zero"]
    seq += ["K2_C_cells"] * (levels * layouts)
    seq += ["K3_C_real"] * real_samples
    seq += ["K4_B_dense"] * (levels * layouts)
    seq += ["K5_A_ann"] * ann_samples
    return seq


def validate_a5(segments, ctx, boots):
    checks = {}
    levels, layouts = ctx["levels"], ctx["layouts"]
    real_samples, ann_samples = ctx["real_samples"], ctx["ann_samples"]
    expected_seq = expected_a5_sequence(levels, layouts, real_samples, ann_samples)
    rows = [r for s in segments for r in s["parsed"]["rows"]]
    add_check(checks, "a5_row_count", len(rows) == len(expected_seq) * 6 * boots,
              {"rows": len(rows), "expected": len(expected_seq) * 6 * boots})
    ok = True
    details = []
    for s in segments:
        p = s["parsed"]
        if not p["start"] or p["summary"] is None:
            ok = False
            details.append(f"{s['label']}: missing start/summary")
            continue
        if p["start"]["levels"] != levels or p["start"]["layouts"] != layouts or p["start"]["rounds"] != 6:
            ok = False
            details.append(f"{s['label']}: start {p['start']}")
        if p["summary"]["status"] != "PASS" or p["summary"]["rows"] != len(expected_seq) * 6:
            ok = False
            details.append(f"{s['label']}: summary {p['summary']}")
        if len(p["rows"]) != len(expected_seq) * 6:
            ok = False
            details.append(f"{s['label']}: rows {len(p['rows'])}")
            continue
        for rnd in range(6):
            seq = [r for r in p["rows"] if r["round"] == rnd]
            if [r["kernel"] for r in seq] != expected_seq:
                ok = False
                details.append(f"{s['label']}: round {rnd} kernel sequence")
                break
            expected_order = "forward" if rnd % 2 == 0 else "reverse"
            if any(r["order"] != expected_order for r in seq):
                ok = False
                details.append(f"{s['label']}: round {rnd} order")
                break
    add_check(checks, "a5_structure", ok, details[:8])
    counts = Counter(r["kernel"] for r in rows)
    expected_counts = Counter({k: v * 6 * boots for k, v in Counter(expected_seq).items()})
    add_check(checks, "a5_kernel_counts", counts == expected_counts,
              {"actual": dict(counts), "expected": dict(expected_counts)})
    add_check(checks, "a5_cycles_positive", all(r["cycles"] > 0 for r in rows))
    add_check(checks, "a5_k0_hash_zero", all(r["hash"] == 0 for r in rows if r["kernel"] == "K0_empty"))
    k3_bad = [r for r in rows if r["kernel"] == "K3_C_real" and
              r["hash"] != ctx["snn_hashes"][r["sample"]]]
    add_check(checks, "a5_k3_hashes", not k3_bad,
              [f"sample {r['sample']}" for r in k3_bad[:8]])
    k5_bad = [r for r in rows if r["kernel"] == "K5_A_ann" and
              r["hash"] != ctx["ann_hashes"][r["sample"]]]
    add_check(checks, "a5_k5_hashes", not k5_bad,
              [f"sample {r['sample']}" for r in k5_bad[:8]])
    k2 = {(r.get("boot", 0), r["round"], r["level"], r["layout"]): r["hash"]
          for r in rows if r["kernel"] == "K2_C_cells"}
    k4 = {(r.get("boot", 0), r["round"], r["level"], r["layout"]): r["hash"]
          for r in rows if r["kernel"] == "K4_B_dense"}
    add_check(checks, "a5_k2_equals_k4", all(k2.get(k) == v for k, v in k4.items()))
    by_key = defaultdict(set)
    for r in rows:
        by_key[(r["kernel"], r["level"], r["layout"], r["sample"])].add(r["hash"])
    add_check(checks, "a5_hash_stable", all(len(v) == 1 for v in by_key.values()))
    add_check(checks, "a5_k1_nonzero_zero",
              all(r["nonzero"] == 0 for r in rows if r["kernel"] == "K1_C_zero"))
    add_check(checks, "a5_k2_cells_positive",
              all(r["cells"] > 0 and r["nonzero"] > 0 for r in rows if r["kernel"] == "K2_C_cells"))
    return checks


def validate_stm32(segments, ctx, boots):
    checks = {}
    rows = [r for s in segments for r in s["parsed"]["rows"]]
    expected = 20 * 6 * boots
    add_check(checks, "stm32_row_count", len(rows) == expected,
              {"rows": len(rows), "expected": expected})
    ok = True
    details = []
    for s in segments:
        p = s["parsed"]
        if not p["start"] or p["summary"] is None:
            ok = False
            details.append(f"{s['label']}: missing start/summary")
            continue
        if p["start"]["samples"] != 20 or p["start"]["rounds"] != 6:
            ok = False
            details.append(f"{s['label']}: start {p['start']}")
        if p["summary"]["status"] != "PASS":
            ok = False
            details.append(f"{s['label']}: summary {p['summary']}")
        if len(p["rows"]) != 120:
            ok = False
            details.append(f"{s['label']}: rows {len(p['rows'])}")
            continue
        for rnd in range(6):
            seq = [r for r in p["rows"] if r["round"] == rnd]
            if [r["sample"] for r in seq] != list(range(20)):
                ok = False
                details.append(f"{s['label']}: round {rnd} sample order")
                break
    add_check(checks, "stm32_structure", ok, details[:8])
    add_check(checks, "stm32_cycles_positive", all(r["cycles"] > 0 for r in rows))
    has_ok = any("ok" in r for r in rows)
    if has_ok:
        add_check(checks, "stm32_run_ok", all(r.get("ok") == 1 for r in rows))
    has_hash = any("hash" in r for r in rows)
    hash_status = "NOT_EMITTED"
    if has_hash:
        by_sample = defaultdict(set)
        bad = []
        for r in rows:
            if "hash" not in r:
                bad.append(f"sample {r['sample']} missing hash")
            else:
                by_sample[r["sample"]].add(r["hash"])
        if any(len(v) != 1 for v in by_sample.values()):
            bad.append("hash not stable within sample")
        hash_status = "EMITTED_STABLE" if not bad else "FAIL"
        add_check(checks, "stm32_hash_stable", not bad, bad[:8])
    return checks, hash_status


def validate(segments, ctx, kind, args):
    checks = {}
    notes = []
    if kind == "a2":
        modes = []
        if args.a2_mode in ("independent", "both"):
            modes.append("independent")
        if args.a2_mode in ("interleaved", "both"):
            modes.append("interleaved")
        for mode in modes:
            sub = validate_a2(segments, ctx, mode, args.boots)
            for k, v in sub.items():
                checks[f"{mode}_{k}"] = v
        if not segments:
            checks["segments_present"] = False
    elif kind == "a4":
        checks.update(validate_a4(segments, ctx, args.boots))
    elif kind == "a5":
        checks.update(validate_a5(segments, ctx, args.boots))
    elif kind == "stm32":
        sub, hash_status = validate_stm32(segments, ctx, args.boots)
        checks.update(sub)
        notes.append("STM32 RQ5 is a runtime/library timing comparison only; not numerical equivalence between model exports.")
        if hash_status == "NOT_EMITTED":
            notes.append("STM32 RQ5 firmware does not emit an output hash; row/round/cycle checks only.")
        elif hash_status == "EMITTED_STABLE":
            notes.append("STM32 RQ5 output hash is stable within each sample, but is not compared to the portable export.")
    else:
        raise SystemExit(f"unknown kind {kind}")

    # Non-boolean metadata should not participate in all().
    bool_checks = {k: v for k, v in checks.items() if isinstance(v, bool)}
    all_ok = bool(bool_checks) and all(bool_checks.values())
    status = "PASS" if all_ok else "FAIL"
    if all_ok and notes:
        status = "PASS_WITH_NOTES"
    return checks, status, notes


def bootstrap_median_ci(values, resamples=10000, seed=20261127):
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    out = []
    for _ in range(resamples):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        out.append(statistics.median(sample))
    out.sort()
    return [out[int(0.025 * resamples)], out[int(0.975 * resamples)]]


def bootstrap_ratio_ci(pairs, resamples=10000, seed=20261127):
    if not pairs:
        return None
    rng = random.Random(seed)
    n = len(pairs)
    med_ratios = []
    ratio_medians = []
    for _ in range(resamples):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        vals = [a / b for a, b in sample]
        med_ratios.append(statistics.median(vals))
        ratio_medians.append(statistics.median([a for a, _ in sample]) /
                             statistics.median([b for _, b in sample]))
    med_ratios.sort()
    ratio_medians.sort()
    return {
        "median_of_paired_ratios": [med_ratios[int(0.025 * resamples)], med_ratios[int(0.975 * resamples)]],
        "ratio_of_medians": [ratio_medians[int(0.025 * resamples)], ratio_medians[int(0.975 * resamples)]],
    }


def timing_series(rows, series_field, case_fields, predecessor_field=None,
                  predecessor_mode=None, predecessor_sequence_fields=None,
                  predecessor_rows=None):
    groups = defaultdict(list)
    for r in rows:
        groups[str(r[series_field])].append(r)
    pred_map = {}
    if predecessor_field and predecessor_rows is not None:
        seqs = defaultdict(list)
        seq_fields = predecessor_sequence_fields or (["boot", "round"] + list(case_fields))
        for r in predecessor_rows:
            seqs[tuple(r.get(f, 0) for f in seq_fields)].append(r)
        for seq in seqs.values():
            seq.sort(key=lambda r: r.get("_seq", 0))
            for i, r in enumerate(seq):
                pred_map[id(r)] = seq[i - 1][predecessor_field] if i else "first"
    out = {}
    for series, rs in groups.items():
        case_values = defaultdict(list)
        round_values = defaultdict(list)
        for r in rs:
            key = tuple(r[f] for f in case_fields)
            case_values[key].append(r["cycles"])
            round_values[r["round"]].append(r["cycles"])
        case_medians = {k: statistics.median(v) for k, v in case_values.items()}
        round_medians = {str(rnd): statistics.median(v) for rnd, v in sorted(round_values.items())}
        rv = list(round_medians.values())
        round_range = (max(rv) - min(rv)) if rv else None
        round_range_pct = pct(max(rv), min(rv)) if rv and min(rv) else None
        case_ranges = [pct(max(v), min(v)) for v in case_values.values() if min(v)]
        strata = {}
        if predecessor_mode == "cold_boot":
            strata["cold_boot"] = {"rows": len(rs), "median_cycles": statistics.median(
                [r["cycles"] for r in rs])}
        elif predecessor_field:
            if pred_map:
                for r in rs:
                    pred = pred_map.get(id(r), "first")
                    strata.setdefault(pred, []).append(r["cycles"])
            else:
                seqs = defaultdict(list)
                seq_fields = predecessor_sequence_fields or (["boot", "round"] + list(case_fields))
                for r in rs:
                    seqs[tuple(r.get(f, 0) for f in seq_fields)].append(r)
                for seq in seqs.values():
                    seq.sort(key=lambda r: r.get("_seq", 0))
                    for i, r in enumerate(seq):
                        pred = seq[i - 1][predecessor_field] if i else "first"
                        strata.setdefault(pred, []).append(r["cycles"])
            strata = {k: {"rows": len(v), "median_cycles": statistics.median(v)}
                      for k, v in strata.items()}
        base = statistics.median([r["cycles"] for r in rs])
        for v in strata.values():
            v["delta_pct_vs_series_median"] = pct(v["median_cycles"], base)
        out[series] = {
            "rows": len(rs),
            "cases": len(case_values),
            "median_cycles": base,
            "bootstrap_median_ci95": bootstrap_median_ci([r["cycles"] for r in rs]),
            "round_medians": round_medians,
            "round_range_cycles": round_range,
            "round_range_pct": round_range_pct,
            "round_range_gt_1pct": bool(round_range_pct is not None and round_range_pct > 1.0),
            "per_case_round_range_pct": {
                "median": statistics.median(case_ranges) if case_ranges else None,
                "max": max(case_ranges) if case_ranges else None,
                "cases_over_1pct": sum(1 for x in case_ranges if x > 1.0),
                "cases": len(case_ranges),
            },
            "predecessor_strata": strata,
        }
    return out


def ratio_series(rows, numerator, denominator, case_fields):
    case_engine = defaultdict(list)
    case_round_engine = defaultdict(list)
    for r in rows:
        key = tuple(r[f] for f in case_fields)
        case_engine[(key, r["engine"])].append(r["cycles"])
        case_round_engine[(key, r["round"], r["engine"])].append(r["cycles"])
    case_med = {k: statistics.median(v) for k, v in case_engine.items()}
    keys = sorted({k for k, _ in case_med}, key=str)
    pairs = []
    for key in keys:
        a = case_med.get((key, numerator))
        b = case_med.get((key, denominator))
        if a is not None and b is not None and b:
            pairs.append((a, b))
    if not pairs:
        return None
    round_ratios = defaultdict(list)
    round_keys = sorted({(key, rnd) for key, rnd, _ in case_round_engine}, key=str)
    for key, rnd in round_keys:
        a = case_round_engine.get((key, rnd, numerator))
        b = case_round_engine.get((key, rnd, denominator))
        if a and b:
            round_ratios[rnd].append(statistics.median(a) / statistics.median(b))
    round_medians = {str(k): statistics.median(v) for k, v in sorted(round_ratios.items())}
    rv = list(round_medians.values())
    ratios = [a / b for a, b in pairs]
    return {
        "pairs": len(pairs),
        "median_of_paired_ratios": statistics.median(ratios),
        "ratio_of_medians": statistics.median([a for a, _ in pairs]) /
                            statistics.median([b for _, b in pairs]),
        "bootstrap_ci95": bootstrap_ratio_ci(pairs),
        "round_median_ratios": round_medians,
        "round_range_pct": pct(max(rv), min(rv)) if rv and min(rv) else None,
        "round_range_gt_1pct": bool(rv and min(rv) and pct(max(rv), min(rv)) > 1.0),
    }


def timing_report(rows, kind):
    if kind == "a2":
        independent = [r for r in rows if r.get("mode") == "independent"]
        interleaved = [r for r in rows if r.get("mode") == "interleaved"]
        out = {}
        if independent:
            out["independent"] = timing_series(
                independent, "engine", ["sample"], predecessor_mode="cold_boot")
            out["independent_ratios"] = {
                key: ratio_series(independent, num, den, ["sample"])
                for key, num, den in (("C_over_B", "C", "B"),
                                      ("A_over_B", "A", "B"),
                                      ("A_over_C", "A", "C"))
            }
        if interleaved:
            out["interleaved"] = timing_series(
                interleaved, "engine", ["sample"], predecessor_field="engine",
                predecessor_rows=interleaved)
            out["interleaved_ratios"] = {
                key: ratio_series(interleaved, num, den, ["sample"])
                for key, num, den in (("C_over_B", "C", "B"),
                                      ("A_over_B", "A", "B"),
                                      ("A_over_C", "A", "C"))
            }
        return out
    if kind == "a4":
        out = {
            "by_engine": timing_series(rows, "engine", ["T", "sample"],
                                   predecessor_field="engine", predecessor_rows=rows),
            "ratios_by_T": {},
        }
        for T in (4, 8, 16, 25):
            sub = [r for r in rows if r["T"] == T]
            out["ratios_by_T"][str(T)] = {
                key: ratio_series(sub, num, den, ["sample"])
                for key, num, den in (("C_over_B", "C", "B"),
                                      ("A_over_B", "A", "B"),
                                      ("A_over_C", "A", "C"))
            }
        return out
    if kind == "a5":
        return {
            "by_kernel": timing_series(rows, "kernel", ["level", "layout", "sample"],
                                       predecessor_field="kernel",
                                       predecessor_sequence_fields=["boot", "round"],
                                       predecessor_rows=rows),
        }
    if kind == "stm32":
        return {"by_engine": timing_series(rows, "engine", ["sample"])}
    return {}


def hygiene_flags(timing):
    flags = []

    def walk(prefix, obj):
        if not isinstance(obj, dict):
            return
        if obj.get("round_range_gt_1pct"):
            flags.append(prefix)
            return
        for key, value in obj.items():
            if key in ("round_medians", "predecessor_strata", "per_case_round_range_pct",
                       "bootstrap_median_ci95", "bootstrap_ci95"):
                continue
            walk(f"{prefix}.{key}" if prefix else str(key), value)

    walk("", timing)
    return flags


def open_serial(port, baud):
    if serial is None:
        raise SystemExit("pyserial is not installed; cannot capture serial")
    ser = serial.Serial(port, baud, timeout=0.2, write_timeout=1)
    try:
        ser.dtr = False
        ser.rts = False
    except Exception:
        pass
    time.sleep(0.2)
    return ser


def esp32_reset(ser):
    ser.reset_input_buffer()
    ser.dtr = False
    ser.rts = True
    time.sleep(0.15)
    ser.rts = False
    time.sleep(0.08)


def read_for(ser, end_marker, timeout, raw, lines, start_marker=None):
    deadline = time.time() + timeout
    started = start_marker is None
    while time.time() < deadline:
        chunk = ser.readline()
        if not chunk:
            continue
        raw.extend(chunk)
        text = chunk.decode("utf-8", "replace").strip()
        if not text:
            continue
        lines.append(text)
        if not started and start_marker and text.startswith(start_marker):
            started = True
        if end_marker and text.startswith(end_marker):
            return True
    return False


def wait_for(ser, marker, timeout, raw, lines):
    deadline = time.time() + timeout
    while time.time() < deadline:
        chunk = ser.readline()
        if not chunk:
            continue
        raw.extend(chunk)
        text = chunk.decode("utf-8", "replace").strip()
        if text:
            lines.append(text)
            if text.startswith(marker):
                return True
    return False


def capture_esp32_segment(port, baud, ready, command, end_marker, timeout, label):
    ser = open_serial(port, baud)
    raw = bytearray()
    lines = []
    try:
        esp32_reset(ser)
        ready_seen = wait_for(ser, ready, 5.0, raw, lines) if ready else False
        if command:
            if not ready_seen:
                time.sleep(0.2)
            ser.write(command.encode("ascii"))
            ser.flush()
        finished = read_for(ser, end_marker, timeout, raw, lines)
    finally:
        ser.close()
    return {
        "label": label,
        "reset_method": "dtr_rts_pulse",
        "boot_method": "app_boot_after_reset",
        "ready_marker": ready,
        "ready_seen": ready_seen if ready else None,
        "command": command,
        "end_marker": end_marker,
        "finished": finished,
        "lines": lines,
        "raw": bytes(raw),
    }


def find_openocd(explicit=None):
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise SystemExit(f"openocd not found: {p}")
    which = shutil.which("openocd")
    if which:
        return Path(which)
    roots = [
        Path("<local-path>"),
        Path("<local-path>"),
        Path("<local-path>"),
    ]
    for root in roots:
        if root.exists():
            hits = sorted(root.rglob("openocd.exe"))
            if hits:
                return hits[0]
    return None


def find_openocd_scripts(ocd, explicit=None):
    if explicit:
        p = Path(explicit)
        if (p / "interface" / "cmsis-dap.cfg").is_file():
            return p
        raise SystemExit(f"openocd scripts dir not found: {p}")
    if ocd is None:
        return None
    for candidate in (ocd.parent.parent / "scripts", ocd.parent / "scripts"):
        if (candidate / "interface" / "cmsis-dap.cfg").is_file():
            return candidate
    roots = [
        Path("<local-path>"),
        Path("<local-path>"),
        Path("<local-path>"),
    ]
    for root in roots:
        if root.exists():
            hits = sorted(root.rglob("cmsis-dap.cfg"))
            if hits:
                return hits[0].parent.parent
    return None


def run_openocd(ocd, scripts, commands, log_path, timeout=60):
    if ocd is None:
        raise SystemExit("openocd is required for this operation")
    cmd = [str(ocd)]
    if scripts:
        cmd += ["-s", str(scripts)]
    cmd += ["-f", "interface/cmsis-dap.cfg", "-c", "transport select swd",
            "-f", "target/stm32f4x.cfg"]
    for c in commands:
        cmd += ["-c", c]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    text = proc.stdout + proc.stderr
    Path(log_path).write_text(text, encoding="utf-8")
    return proc.returncode, text


def openocd_identity(ocd, scripts, out_dir, verify_flash, bin_path):
    readback = out_dir / "flash_readback.bin"
    cmds = [
        "adapter speed 1000",
        "gdb_port disabled",
        "tcl_port disabled",
        "telnet_port disabled",
        "init",
        "reset halt",
        'puts [format "TARGET IDCODE=0x%08x" [lindex [read_memory 0xE0042000 32 1] 0]]',
        'puts [format "UID=%08x%08x%08x" [lindex [read_memory 0x1FFF7A10 32 1] 0] [lindex [read_memory 0x1FFF7A14 32 1] 0] [lindex [read_memory 0x1FFF7A18 32 1] 0]]',
        'puts [format "FLASH_KB=%d" [lindex [read_memory 0x1FFF7A22 16 1] 0]]',
    ]
    if verify_flash and bin_path:
        cmds.append(f'dump_image "{readback.as_posix()}" 0x08000000 {bin_path.stat().st_size}')
    cmds += ["reset run", "shutdown"]
    code, text = run_openocd(ocd, scripts, cmds, out_dir / "identity_openocd.log")
    info = {"returncode": code, "log": (out_dir / "identity_openocd.log").name}
    m = re.search(r"(?:TARGET\s+)?IDCODE=0x([0-9a-fA-F]+)", text)
    u = re.search(r"UID=([0-9a-fA-F]{24})", text)
    if u is None:
        u = re.search(r"UID0=0x([0-9a-fA-F]+)\s+UID1=0x([0-9a-fA-F]+)\s+UID2=0x([0-9a-fA-F]+)", text)
    kb = re.search(r"FLASH_KB=(\d+)", text)
    if m and u and kb:
        uid = u.group(1).upper() if len(u.groups()) == 1 else (
            f"{u.group(1)}{u.group(2)}{u.group(3)}".upper())
        info.update({
            "idcode": "0x" + m.group(1).lower(),
            "uid": uid,
            "flash_kb": int(kb.group(1)),
            "identity_ok": True,
        })
    else:
        info["identity_ok"] = False
        info["error"] = "TARGET/UID/FLASH lines not found"
    if verify_flash and bin_path and readback.is_file():
        rb_sha = sha256(readback)
        info["flash_readback"] = readback.name
        info["flash_readback_bytes"] = readback.stat().st_size
        info["flash_readback_sha256"] = rb_sha
        info["flash_readback_match"] = rb_sha == sha256(bin_path)
    else:
        info["flash_readback_match"] = None
    return info


def openocd_reset(ocd, scripts, out_dir, label):
    cmds = ["adapter speed 1000", "gdb_port disabled", "tcl_port disabled",
            "telnet_port disabled", "init", "reset run", "shutdown"]
    code, _ = run_openocd(ocd, scripts, cmds, out_dir / f"reset_{label}.log")
    return code == 0


def capture_stm32_segment(port, baud, ocd, scripts, out_dir, label, timeout, reset_mode):
    ser = open_serial(port, baud)
    raw = bytearray()
    lines = []
    try:
        if reset_mode == "openocd" and ocd is not None:
            openocd_reset(ocd, scripts, out_dir, label)
        elif reset_mode == "manual":
            print(f"[{label}] press RESET on the STM32 now; waiting for RQ5_START ...", flush=True)
        finished = read_for(ser, "RQ5_SUMMARY", timeout, raw, lines, start_marker="RQ5_START")
    finally:
        ser.close()
    return {
        "label": label,
        "reset_method": reset_mode,
        "boot_method": "reset_run_boot_print",
        "ready_marker": "RQ5_START",
        "ready_seen": any(x.startswith("RQ5_START") for x in lines),
        "command": None,
        "end_marker": "RQ5_SUMMARY",
        "finished": finished,
        "lines": lines,
        "raw": bytes(raw),
    }


def esptool_mac(port, out_dir):
    cmd = [sys.executable, "-m", "esptool", "--port", port, "read_mac"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
    except Exception as exc:
        return {"status": "UNAVAILABLE", "error": str(exc)}
    text = proc.stdout + proc.stderr
    (out_dir / "identity_esptool.log").write_text(text, encoding="utf-8")
    m = re.search(r"MAC:\s*([0-9a-fA-F:]{17})", text)
    return {
        "status": "PASS" if proc.returncode == 0 and m else "FAIL",
        "returncode": proc.returncode,
        "mac": m.group(1).lower() if m else None,
        "log": "identity_esptool.log",
    }


def esptool_verify(port, bin_path, out_dir):
    cmd = [sys.executable, "-m", "esptool", "--port", port, "--baud", "921600",
           "verify_flash", "0x10000", str(bin_path)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
    except Exception as exc:
        return {"status": "UNAVAILABLE", "error": str(exc)}
    text = proc.stdout + proc.stderr
    (out_dir / "flash_verify_esptool.log").write_text(text, encoding="utf-8")
    return {
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "returncode": proc.returncode,
        "log": "flash_verify_esptool.log",
        "offset": "0x10000",
        "bin": bin_path.as_posix(),
    }


def write_rows_csv(path, rows):
    fields = ["segment", "mode", "boot", "dataset", "round", "order", "sample", "engine",
              "T", "kernel", "level", "layout", "cells", "nonzero", "hidden",
              "cycles", "hash", "input_hash", "status", "match", "expected"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def write_summary(path, result):
    lines = [f"# Capture: {result['image']}", "", f"Status: **{result['status']}**", ""]
    ident = result.get("identity", {})
    fw = result.get("firmware", {})
    boot = result.get("boot", {})
    lines += ["## Identity / firmware / boot", "",
              f"- MAC / UID: `{ident.get('mac') or ident.get('uid')}`",
              f"- Identity status: `{ident.get('status', ident.get('identity_ok'))}`",
              f"- Firmware bin SHA-256: `{fw.get('bin_sha256')}`",
              f"- Manifest SHA match: `{fw.get('sha_match')}`",
              f"- Flash readback/verify: `{fw.get('flash_verify')}`",
              f"- Reset method: `{boot.get('reset_method')}`",
              f"- Boot method: `{boot.get('boot_method')}`",
              ""]
    lines += ["## Validation", "", "| check | result |", "|---|---|"]
    for k, v in result["checks"].items():
        if isinstance(v, bool):
            lines.append(f"| `{k}` | {'PASS' if v else 'FAIL'} |")
    lines.append("")
    if result.get("notes"):
        lines += ["## Notes", ""] + [f"- {n}" for n in result["notes"]] + [""]
    timing = result.get("timing", {})
    lines += render_timing(timing)
    if result.get("timing_hygiene"):
        lines += ["## Timing hygiene", "", f"`{result['timing_hygiene']}`", ""]
        for flag in result.get("timing_flags", []):
            lines.append(f"- round range >1%: `{flag}`")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _num(value, digits=4, suffix=""):
    if value is None:
        return "-"
    return f"{value:.{digits}f}{suffix}"


def _ci(value, digits=6):
    if not value:
        return "-"
    return f"[{value[0]:.{digits}f}, {value[1]:.{digits}f}]"


def render_timing(timing, prefix=""):
    lines = [f"## Timing: {prefix or 'all'}", ""]
    rows = []
    ratios = []
    nested = []

    def walk(name, obj):
        if not isinstance(obj, dict):
            return
        if "median_cycles" in obj:
            rows.append((name, obj))
            return
        if "pairs" in obj:
            ratios.append((name, obj))
            return
        for k, v in obj.items():
            if k in ("round_medians", "predecessor_strata", "per_case_round_range_pct",
                     "bootstrap_median_ci95", "bootstrap_ci95", "round_median_ratios"):
                continue
            walk(f"{name}.{k}" if name else str(k), v)

    walk("", timing)
    if rows:
        lines += ["| series | rows | median cycles | round range % | bootstrap median CI95 |",
                  "|---|---:|---:|---:|---|"]
        for name, rec in rows:
            ci = rec.get("bootstrap_median_ci95")
            ci_text = f"[{ci[0]:.1f}, {ci[1]:.1f}]" if ci else "-"
            lines.append(f"| `{name}` | {rec.get('rows')} | {_num(rec.get('median_cycles'), 1)} | "
                         f"{_num(rec.get('round_range_pct'), 4)} | {ci_text} |")
        lines.append("")
    if ratios:
        lines += ["| ratio | pairs | median | CI95 (median ratio) | CI95 (ratio of medians) | round range % |",
                  "|---|---:|---:|---|---|---:|"]
        for name, rec in ratios:
            ci = rec.get("bootstrap_ci95") or {}
            lines.append(f"| `{name}` | {rec.get('pairs')} | {_num(rec.get('median_of_paired_ratios'), 6)} | "
                         f"{_ci(ci.get('median_of_paired_ratios'))} | "
                         f"{_ci(ci.get('ratio_of_medians'))} | "
                         f"{_num(rec.get('round_range_pct'), 4)} |")
        lines.append("")
    for name, rec in rows:
        if not rec.get("predecessor_strata"):
            continue
        lines += [f"### Predecessor strata: `{name}`", "",
                  "| predecessor | rows | median cycles | delta vs series median % |",
                  "|---|---:|---:|---:|"]
        for pred, srec in rec["predecessor_strata"].items():
            lines.append(f"| `{pred}` | {srec.get('rows')} | {_num(srec.get('median_cycles'), 1)} | "
                         f"{_num(srec.get('delta_pct_vs_series_median'), 4)} |")
        lines.append("")
    return lines


def write_manifest(out_dir):
    entries = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file() and p.name != "CAPTURE_MANIFEST.json":
            entries.append({
                "path": p.relative_to(out_dir).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": sha256(p),
            })
    data = {
        "manifest_id": "CIE6053-CAPTURE-2026-11-27",
        "generated_at": now(),
        "directory": out_dir.relative_to(ROOT).as_posix() if out_dir.is_relative_to(ROOT) else str(out_dir),
        "file_count": len(entries),
        "total_bytes": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    (out_dir / "CAPTURE_MANIFEST.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def cmd_capture(args):
    if args.image not in IMAGE_CONFIG:
        raise SystemExit(f"unknown image {args.image}")
    if not args.port:
        raise SystemExit("--port is required")
    cfg = IMAGE_CONFIG[args.image]
    fw = firmware_info(args.image)
    if not fw["sha_match"]:
        raise SystemExit("local firmware SHA does not match FIRMWARE_MANIFEST.json")

    out_dir = Path(args.out) if args.out else CAPTURES / args.image
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    guard_paths(out_dir, ["*.json", "*.md", "*.csv", "*.log", "*.bin"])

    identity = {}
    boot = {"reset_method": None, "boot_method": None}
    segments = []
    ocd = scripts = None

    if cfg["platform"] == "esp32":
        identity = esptool_mac(args.port, out_dir)
        identity["expected_mac"] = args.expected_mac
        identity["mac_match"] = (identity.get("mac") == args.expected_mac.lower()
                                 if args.expected_mac else None)
        boot = {"reset_method": "dtr_rts_pulse", "boot_method": "app_boot_after_reset"}
        if not args.no_flash_verify:
            identity["flash_verify"] = esptool_verify(args.port, ROOT / fw["bin"], out_dir)
        else:
            identity["flash_verify"] = {"status": "SKIPPED"}
        fw["flash_verify"] = identity["flash_verify"]["status"]
        if args.expected_mac and not identity["mac_match"]:
            raise SystemExit(f"MAC mismatch: got {identity.get('mac')}, expected {args.expected_mac}")
        if identity["flash_verify"]["status"] == "FAIL":
            raise SystemExit("flash verify failed; refusing to collect timing from an unknown image")

        if cfg["kind"] == "a2":
            modes = []
            if args.a2_mode in ("independent", "both"):
                modes.append("independent")
            if args.a2_mode in ("interleaved", "both"):
                modes.append("interleaved")
            for mode in modes:
                for b in range(args.boots):
                    if mode == "independent":
                        for eng in "ABC":
                            label = f"a2_single_{eng}_b{b}"
                            seg = capture_esp32_segment(
                                args.port, args.baud, cfg["ready"], eng,
                                "A2_SINGLE_SUMMARY", args.timeout, label)
                            seg.update({"mode": "independent", "boot": b})
                            segments.append(seg)
                    else:
                        label = f"a2_interleaved_b{b}"
                        seg = capture_esp32_segment(
                            args.port, args.baud, cfg["ready"], "R",
                            "A2_SUMMARY", args.timeout, label)
                        seg.update({"mode": "interleaved", "boot": b})
                        segments.append(seg)
        else:
            for b in range(args.boots):
                label = f"{cfg['kind']}_b{b}"
                seg = capture_esp32_segment(
                    args.port, args.baud, cfg["ready"], "R",
                    "A4_SUMMARY" if cfg["kind"] == "a4" else "A5_SUMMARY",
                    args.timeout, label)
                seg.update({"mode": cfg["kind"], "boot": b})
                segments.append(seg)

    elif cfg["platform"] == "stm32":
        ocd = find_openocd(args.openocd)
        scripts = find_openocd_scripts(ocd, args.openocd_scripts)
        if args.reset == "openocd" and ocd is None:
            raise SystemExit("openocd not found; pass --openocd or use --reset manual")
        identity = openocd_identity(ocd, scripts, out_dir, not args.no_flash_verify,
                                    ROOT / fw["bin"]) if ocd else {
            "identity_ok": False, "error": "openocd unavailable", "flash_readback_match": None}
        identity["expected_uid"] = args.expected_uid
        if args.expected_uid and identity.get("uid"):
            identity["uid_match"] = identity["uid"] == args.expected_uid.upper()
        else:
            identity["uid_match"] = None
        if args.no_flash_verify:
            fw["flash_verify"] = "SKIPPED"
        elif identity.get("flash_readback_match") is True:
            fw["flash_verify"] = "PASS"
        elif identity.get("flash_readback_match") is False:
            fw["flash_verify"] = "FAIL"
        else:
            fw["flash_verify"] = "UNAVAILABLE"
        boot = {"reset_method": args.reset, "boot_method": "reset_run_boot_print"}
        if args.expected_uid and identity.get("uid_match") is False:
            raise SystemExit(f"STM32 UID mismatch: got {identity.get('uid')}, expected {args.expected_uid}")
        for b in range(args.boots):
            label = f"rq5_b{b}"
            seg = capture_stm32_segment(args.port, args.baud, ocd, scripts, out_dir,
                                        label, args.timeout, args.reset)
            seg.update({"mode": "stm32", "boot": b})
            segments.append(seg)
    else:
        raise SystemExit(f"unsupported platform {cfg['platform']}")

    # Write raw logs first, then parse.
    all_rows = []
    for seg in segments:
        log_path = out_dir / f"{seg['label']}.log"
        raw_path = out_dir / f"{seg['label']}.bin"
        log_path.write_text("\n".join(seg["lines"]) + ("\n" if seg["lines"] else ""),
                            encoding="utf-8", newline="\n")
        raw_path.write_bytes(seg["raw"])
        seg["log"] = log_path.name
        seg["raw_log"] = raw_path.name

    for seg in segments:
        parse_kind = "a2_single" if seg["mode"] == "independent" else (
            "a2" if seg["mode"] == "interleaved" else seg["mode"])
        seg["parsed"] = parse_segment(parse_kind, seg["lines"])
        for i, row in enumerate(seg["parsed"]["rows"]):
            row["segment"] = seg["label"]
            row["mode"] = seg["mode"]
            row["boot"] = seg["boot"]
            row["_seq"] = i
            all_rows.append(row)

    ctx = load_context(args.image, cfg["kind"])
    checks, status, notes = validate(segments, ctx, cfg["kind"], args)
    checks["firmware_sha_matches_manifest"] = bool(fw.get("sha_match"))
    checks["identity_recorded"] = bool(identity.get("mac") or identity.get("uid"))
    checks["flash_verified"] = fw.get("flash_verify") == "PASS"
    if fw.get("flash_verify") == "UNAVAILABLE":
        notes.append("Flash readback/verify unavailable; local firmware SHA and manifest still recorded.")
    if identity.get("mac_match") is False or identity.get("uid_match") is False:
        checks["identity_match"] = False
    timing = timing_report(all_rows, cfg["kind"])
    flags = hygiene_flags(timing)
    hygiene = "CONDITIONAL" if flags else "STABLE"

    # Identity and flash checks are part of the overall status.
    if identity.get("mac_match") is False or identity.get("uid_match") is False:
        status = "FAIL"
        checks["identity_match"] = False
    if fw.get("flash_verify") == "FAIL":
        status = "FAIL"
        checks["flash_verify"] = False
    if status == "PASS" and (fw.get("flash_verify") != "PASS" or not checks.get("identity_recorded")):
        status = "PASS_WITH_NOTES"
        if fw.get("flash_verify") != "PASS":
            notes.append("Capture is PASS_WITH_NOTES because flash readback/verify is not PASS.")
        if not checks.get("identity_recorded"):
            notes.append("Capture is PASS_WITH_NOTES because MAC/UID could not be read.")

    write_rows_csv(out_dir / "rows.csv", all_rows)
    result = {
        "capture_id": f"CIE6053-CAPTURE-{args.image}-2026-11-27",
        "generated_at": now(),
        "tool": {
            "path": "acceptance/tier2/a5_a6_prep/board_runs_2026-11-27/capture_board.py",
            "sha256": sha256(Path(__file__)),
        },
        "image": args.image,
        "platform": cfg["platform"],
        "kind": cfg["kind"],
        "port": args.port,
        "baud": args.baud,
        "firmware": fw,
        "identity": identity,
        "boot": boot,
        "segments": [
            {k: v for k, v in seg.items() if k not in ("raw", "lines", "parsed")}
            for seg in segments
        ],
        "checks": checks,
        "status": status,
        "notes": notes,
        "timing": timing,
        "timing_flags": flags,
        "timing_hygiene": hygiene,
        "rows": all_rows,
        "artifacts": {
            "rows_csv": "rows.csv",
            "summary": "summary.md",
        },
    }
    (out_dir / "capture.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_summary(out_dir / "summary.md", result)
    manifest = write_manifest(out_dir)
    print(json.dumps({
        "image": args.image,
        "status": status,
        "timing_hygiene": hygiene,
        "rows": len(all_rows),
        "manifest_files": manifest["file_count"],
        "out": out_dir.as_posix(),
    }, ensure_ascii=False, indent=2))
    if status == "FAIL":
        raise SystemExit(1)


def aggregate_cycles(rows, key_fields):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[f] for f in key_fields)].append(r["cycles"])
    return {k: statistics.median(v) for k, v in groups.items()}, groups


def compare_subset(left_rows, right_rows, fields):
    lmap, _ = aggregate_cycles(left_rows, fields)
    rmap, _ = aggregate_cycles(right_rows, fields)
    keys = sorted(set(lmap) & set(rmap), key=str)
    pairs = [(lmap[k], rmap[k]) for k in keys]
    rec = {
        "n_pairs": len(pairs),
        "left_median_cycles": statistics.median(lmap[k] for k in keys) if keys else None,
        "right_median_cycles": statistics.median(rmap[k] for k in keys) if keys else None,
        "status": "PASS" if pairs else "FAIL",
    }
    if not pairs:
        return rec
    rec.update({
        "median_of_paired_ratios": statistics.median([a / b for a, b in pairs]),
        "ratio_of_medians": statistics.median([a for a, _ in pairs]) /
                            statistics.median([b for _, b in pairs]),
        "bootstrap_ci95": bootstrap_ratio_ci(pairs),
    })
    if "round" not in fields:
        left_round = defaultdict(list)
        right_round = defaultdict(list)
        for r in left_rows:
            if "round" in r:
                left_round[r["round"]].append(r["cycles"])
        for r in right_rows:
            if "round" in r:
                right_round[r["round"]].append(r["cycles"])
        rounds = sorted(set(left_round) & set(right_round))
        if rounds:
            rm = {str(rnd): statistics.median(left_round[rnd]) / statistics.median(right_round[rnd])
                  for rnd in rounds}
            vals = list(rm.values())
            rec["per_round_median_ratios"] = rm
            rec["round_range_pct"] = pct(max(vals), min(vals)) if min(vals) else None
    return rec


def cmd_compare(args):
    left_path = Path(args.left)
    right_path = Path(args.right)
    left = json.loads(left_path.read_text(encoding="utf-8"))
    right = json.loads(right_path.read_text(encoding="utf-8"))
    fields = [f.strip() for f in args.pair_key.split(",") if f.strip()]
    group_field = args.group_key.strip() if args.group_key else None
    out = {
        "compare_id": f"CIE6053-COMPARE-{args.label}-2026-11-27",
        "generated_at": now(),
        "left": args.left,
        "right": args.right,
        "pair_key": fields,
        "group_key": group_field,
        "note": args.note,
    }
    if group_field:
        groups = sorted({r[group_field] for r in left["rows"]} &
                        {r[group_field] for r in right["rows"]}, key=str)
        out["groups"] = {
            str(g): compare_subset(
                [r for r in left["rows"] if r[group_field] == g],
                [r for r in right["rows"] if r[group_field] == g],
                fields,
            )
            for g in groups
        }
        out["status"] = "PASS" if out["groups"] and all(
            v["status"] == "PASS" for v in out["groups"].values()) else "FAIL"
        out["n_pairs"] = sum(v["n_pairs"] for v in out["groups"].values())
    else:
        rec = compare_subset(left["rows"], right["rows"], fields)
        out.update(rec)
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (Path.cwd() / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    guard_paths(out_path.parent, [out_path.name])
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if out["status"] == "FAIL":
        raise SystemExit(1)


def cmd_manifest(args):
    root = Path(args.root).resolve() if args.root else CAPTURES
    if not root.exists():
        raise SystemExit(f"capture root does not exist: {root}")
    out = Path(args.out).resolve() if args.out else (HERE / "CAPTURES_MANIFEST.json")
    guard_paths(out.parent, [out.name])
    entries = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p != out and p.name != "CAPTURES_MANIFEST.json":
            entries.append({
                "path": p.relative_to(root).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": sha256(p),
            })
    data = {
        "manifest_id": "CIE6053-CAPTURES-INDEX-2026-11-27",
        "generated_at": now(),
        "root": root.as_posix(),
        "file_count": len(entries),
        "total_bytes": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": out.as_posix(), "file_count": len(entries)}, ensure_ascii=False, indent=2))


def selftest():
    # Synthetic A2 interleaved rows: 20 samples x 6 rounds x 3 engines.
    rows = []
    for b in range(2):
        for rnd in range(6):
            for s in range(20):
                for eng in ORDERS_A2[rnd]:
                    rows.append({
                        "boot": b, "round": rnd, "sample": f"s{s}", "engine": eng,
                        "mode": "interleaved", "_seq": len(rows),
                        "cycles": 1000 + (10 if eng == "A" else 0) + (5 if eng == "C" else 0) +
                                  (s % 3) + (rnd % 2),
                    })
    t = timing_report(rows, "a2")
    assert "interleaved" in t and "C_over_B" in t["interleaved_ratios"]
    assert t["interleaved"]["A"]["round_range_gt_1pct"] in (True, False)
    assert t["interleaved_ratios"]["C_over_B"]["pairs"] == 20
    assert t["interleaved_ratios"]["C_over_B"]["bootstrap_ci95"] is not None
    # Synthetic A5 sequence.
    seq = expected_a5_sequence(10, 3, 3, 3)
    assert len(seq) == 68
    # Synthetic validation of names/order via a fake segment.
    fake = [{
        "mode": "interleaved", "boot": 0, "label": "fake",
        "parsed": {
            "start": {"samples": 20, "rounds": 6},
            "summary": {"status": "PASS", "passed": 360, "total": 360},
            "rows": [
                {"round": rnd, "sample": f"s{s}", "engine": eng, "status": "PASS",
                 "order": ORDERS_A2[rnd], "hash": 0, "input_hash": 0}
                for rnd in range(6) for s in range(20) for eng in ORDERS_A2[rnd]
            ],
        },
    }]
    checks = validate_a2(fake, {"snn_names": [f"s{s}" for s in range(20)],
                                "snn_hashes": [0] * 20,
                                "ann_hashes": [0] * 20,
                                "ann_input_hashes": [0] * 20}, "interleaved", 1)
    assert checks["interleaved_structure"] is True
    assert checks["interleaved_hashes"] is True
    print("SELFTEST PASS: timing, bootstrap, A5 sequence and A2 structure checks")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    cap = sub.add_parser("capture", help="reset, capture and validate one image")
    cap.add_argument("--image", required=True, choices=sorted(IMAGE_CONFIG))
    cap.add_argument("--port", required=True)
    cap.add_argument("--baud", type=int, default=115200)
    cap.add_argument("--out", default=None)
    cap.add_argument("--timeout", type=float, default=300.0)
    cap.add_argument("--boots", type=int, default=1)
    cap.add_argument("--a2-mode", choices=["independent", "interleaved", "both"], default="both")
    cap.add_argument("--expected-mac", default=None)
    cap.add_argument("--expected-uid", default=None)
    cap.add_argument("--openocd", default=None)
    cap.add_argument("--openocd-scripts", default=None)
    cap.add_argument("--reset", choices=["openocd", "manual", "none"], default="openocd")
    cap.add_argument("--no-flash-verify", action="store_true")
    cap.add_argument("--allow-overwrite", action="store_true")
    cap.set_defaults(func=cmd_capture)

    cmp_p = sub.add_parser("compare", help="paired compare two captures")
    cmp_p.add_argument("--left", required=True)
    cmp_p.add_argument("--right", required=True)
    cmp_p.add_argument("--pair-key", default="sample")
    cmp_p.add_argument("--group-key", default=None)
    cmp_p.add_argument("--label", default="paired")
    cmp_p.add_argument("--note", default="")
    cmp_p.add_argument("--out", required=True)
    cmp_p.add_argument("--allow-overwrite", action="store_true")
    cmp_p.set_defaults(func=cmd_compare)

    man = sub.add_parser("manifest", help="SHA-256 index of a capture tree")
    man.add_argument("--root", default=None)
    man.add_argument("--out", default=None)
    man.add_argument("--allow-overwrite", action="store_true")
    man.set_defaults(func=cmd_manifest)

    st = sub.add_parser("selftest", help="offline self-test (no board access)")
    st.set_defaults(func=lambda _args: selftest())

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()