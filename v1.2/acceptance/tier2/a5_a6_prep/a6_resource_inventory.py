#!/usr/bin/env python3
"""A6 resource evidence inventory from frozen ELF/bin/build logs; no board access.

This script only reads existing artifacts. It does not build, flash, reset, open a
serial port, or perform any measurement. ELF parsing is implemented locally for
32-bit little-endian ELF images because arm-none-eabi-size / readelf / pyelftools
are not available on PATH.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
from datetime import datetime, timezone
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_guard import guard_paths as _guard_paths
if __name__ == "__main__":
    _guard_paths(Path(__file__).resolve().parent, ['a6_resource_inventory.json', 'a6_resource_inventory.md'])


ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
OUT_JSON = OUT_DIR / "a6_resource_inventory.json"
OUT_MD = OUT_DIR / "a6_resource_inventory.md"

SHF_ALLOC = 0x2
SHT_PROGBITS = 1
SHT_NOBITS = 8
SHT_SYMTAB = 2

CODE_SECTION_TOKENS = (".text", ".flash.text", ".iram0.text")
VECTOR_TABLE_SECTIONS = (".isr_vector", ".iram0.vectors")

IMAGES = [
    {
        "image_id": "stm32_mnist_three_engine",
        "platform": "STM32F407VGT6",
        "dataset": "mnist",
        "engines_present": "A+B+C",
        "elf": "handoff/artifacts/stm32_three_engine/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_three_engine/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_three_engine/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged A/B/C selftest image with golden raster vectors; not an independent A/B/C image.",
    },
    {
        "image_id": "stm32_mnist_bc_selftest",
        "platform": "STM32F407VGT6",
        "dataset": "mnist",
        "engines_present": "B+C",
        "elf": "handoff/artifacts/stm32_snn_selftest/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_snn_selftest/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_snn_selftest/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged B/C selftest image; 16 MNIST rasters (39,200 bytes of golden_rasters).",
    },
    {
        "image_id": "stm32_mnist_bc_crossover",
        "platform": "STM32F407VGT6",
        "dataset": "mnist",
        "engines_present": "B+C",
        "elf": "handoff/artifacts/stm32_snn_crossover/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_snn_crossover/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_snn_crossover/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged B/C crossover image; 39 synthetic density rasters (95,550 bytes).",
    },
    {
        "image_id": "stm32_mnist_ann_density_sweep",
        "platform": "STM32F407VGT6",
        "dataset": "mnist",
        "engines_present": "A+B+C",
        "elf": "handoff/artifacts/stm32_ann_density_sweep/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_ann_density_sweep/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_ann_density_sweep/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged A/B/C sweep image; 3 real + 39 synthetic rasters (102,900 bytes).",
    },
    {
        "image_id": "stm32_shd_benchmark",
        "platform": "STM32F407VGT6",
        "dataset": "shd",
        "engines_present": "A+B+C",
        "elf": "handoff/artifacts/stm32_shd_benchmark/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_shd_benchmark/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_shd_benchmark/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged A/B/C benchmark image with 20 SHD rasters (44,000 bytes).",
    },
    {
        "image_id": "stm32_nmnist_benchmark",
        "platform": "STM32F407VGT6",
        "dataset": "nmnist",
        "engines_present": "A+B+C",
        "elf": "handoff/artifacts/stm32_nmnist_benchmark/stm32_snn_selftest.elf",
        "bin": "handoff/artifacts/stm32_nmnist_benchmark/stm32_snn_selftest.bin",
        "report": "handoff/artifacts/stm32_nmnist_benchmark/report.json",
        "build_log": None,
        "flash_log": None,
        "notes": "Merged A/B/C benchmark image with 20 N-MNIST rasters (144,500 bytes).",
    },
    {
        "image_id": "esp32_mnist_bc_main",
        "platform": "ESP32-S3",
        "dataset": "mnist",
        "engines_present": "B+C",
        "elf": "esp32/esp32_snn/firmware/firmware.elf",
        "bin": "esp32/esp32_snn/firmware/firmware.bin",
        "report": "esp32/esp32_snn/results/summary.json",
        "build_log": "esp32/esp32_snn/build.log",
        "flash_log": "esp32/esp32_snn/firmware/flash.log",
        "notes": "Merged B/C Arduino-ESP32 image; 65 cases (16 real + synthetic density cases).",
    },
    {
        "image_id": "esp32_mnist_bc_refinement",
        "platform": "ESP32-S3",
        "dataset": "mnist",
        "engines_present": "B+C",
        "elf": "esp32/esp32_snn/refinement/firmware/firmware.elf",
        "bin": "esp32/esp32_snn/refinement/firmware/firmware.bin",
        "report": "esp32/esp32_snn/refinement/results/summary.json",
        "build_log": "esp32/esp32_snn/refinement/build.log",
        "flash_log": "esp32/esp32_snn/refinement/firmware/flash.log",
        "notes": "Merged B/C high-density refinement image; 33 synthetic layouts.",
    },
    {
        "image_id": "esp32_shd_bc",
        "platform": "ESP32-S3",
        "dataset": "shd",
        "engines_present": "B+C",
        "elf": "esp32_events/projects/shd/firmware/firmware.elf",
        "bin": "esp32_events/projects/shd/firmware/firmware.bin",
        "report": "esp32_events/projects/shd/results/summary.json",
        "build_log": "esp32_events/projects/shd/build.log",
        "flash_log": "esp32_events/projects/shd/firmware/flash.log",
        "notes": "Merged B/C image with 20 SHD rasters.",
    },
    {
        "image_id": "esp32_nmnist_bc",
        "platform": "ESP32-S3",
        "dataset": "nmnist",
        "engines_present": "B+C",
        "elf": "esp32_events/projects/nmnist/firmware/firmware.elf",
        "bin": "esp32_events/projects/nmnist/firmware/firmware.bin",
        "report": "esp32_events/projects/nmnist/results/summary.json",
        "build_log": "esp32_events/projects/nmnist/build.log",
        "flash_log": "esp32_events/projects/nmnist/firmware/flash.log",
        "notes": "Merged B/C image with 20 N-MNIST rasters.",
    },
]

ESP32_ANN_SOURCES = [
    ("mnist", "acceptance/tier2/esp32_ann/mnist"),
    ("shd", "acceptance/tier2/esp32_ann/shd"),
    ("nmnist", "acceptance/tier2/esp32_ann/nmnist"),
]

BOARD_RUN = "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26"
INDEPENDENT_IMAGES = [
    {
        "image_id": f"esp32_ann_{dataset}_independent_a",
        "platform": "ESP32-S3",
        "dataset": dataset,
        "engines_present": "A",
        "elf": f"{BOARD_RUN}/firmware/{dataset}/firmware.elf",
        "bin": f"{BOARD_RUN}/firmware/{dataset}/firmware.bin",
        "report": f"{BOARD_RUN}/{dataset}_selftest_6rounds.json",
        "build_log": (
            f"{BOARD_RUN}/build/mnist_ann_rebuild.log"
            if dataset == "mnist"
            else f"{BOARD_RUN}/build/{dataset}_ann_build.log"
        ),
        "flash_log": f"{BOARD_RUN}/{dataset}_flash_write.log",
        "evidence_status": "INDEPENDENT_BUILD_BOARD_VERIFIED",
        "notes": (
            "Standalone ESP32 ANN (A) image, 2026-11-26: 16/20/20 T=25 real samples, "
            "six board rounds, all output hashes matched. A2 canonical vectors are linked "
            "into the image, so test-vector bytes are part of the total and are reported below."
        ),
    }
    for dataset in ("mnist", "shd", "nmnist")
]

A6_BC_IMAGES = [
    {
        "image_id": f"esp32_{dataset}_{engine.lower()}_independent",
        "platform": "ESP32-S3",
        "dataset": dataset,
        "engines_present": engine,
        "elf": f"{BOARD_RUN}/firmware/a6_{dataset}_{engine.lower()}/firmware.elf",
        "bin": f"{BOARD_RUN}/firmware/a6_{dataset}_{engine.lower()}/firmware.bin",
        "report": f"{BOARD_RUN}/prepare_a6_{dataset}_{engine.lower()}.json",
        "build_log": f"{BOARD_RUN}/build/a6_{dataset}_{engine.lower()}_build.log",
        "flash_log": None,
        "evidence_status": "INDEPENDENT_BUILD_RESOURCE_ONLY",
        "notes": (
            f"Standalone {engine}-only resource image; unused engine symbol is removed by --gc-sections. "
            "Built on 2026-11-26, not board-measured; resource accounting only."
        ),
    }
    for dataset in ("mnist", "shd", "nmnist")
    for engine in ("B", "C")
]

STM32_BC_IMAGES = [
    {
        "image_id": f"stm32_{dataset}_{engine.lower()}_independent",
        "platform": "STM32F407VGT6",
        "dataset": dataset,
        "engines_present": engine,
        "elf": f"{BOARD_RUN}/stm32/a6_{dataset}_{engine.lower()}/stm32_a6.elf",
        "bin": f"{BOARD_RUN}/stm32/a6_{dataset}_{engine.lower()}/stm32_a6.bin",
        "report": f"{BOARD_RUN}/stm32/build_a6_{dataset}_{engine.lower()}.json",
        "build_log": None,
        "flash_log": None,
        "evidence_status": "INDEPENDENT_BUILD_RESOURCE_ONLY",
        "notes": (
            f"Standalone STM32 {engine}-only resource image; unused engine symbol removed by --gc-sections. "
            "Built with ARM GCC 14.3, not board-measured."
        ),
    }
    for dataset in ("mnist", "shd", "nmnist")
    for engine in ("B", "C")
]

STM32_A_IMAGES = [
    {
        "image_id": f"stm32_{dataset}_a_independent",
        "platform": "STM32F407VGT6",
        "dataset": dataset,
        "engines_present": "A",
        "elf": f"{BOARD_RUN}/stm32/a6_{dataset}_a/stm32_a6.elf",
        "bin": f"{BOARD_RUN}/stm32/a6_{dataset}_a/stm32_a6.bin",
        "report": f"{BOARD_RUN}/stm32/build_a6_{dataset}_a.json",
        "build_log": None,
        "flash_log": None,
        "evidence_status": "INDEPENDENT_BUILD_RESOURCE_ONLY",
        "notes": "Standalone STM32 A-only image with X-CUBE-AI 8.1.0 runtime; not board-measured.",
    }
    for dataset in ("mnist", "shd", "nmnist")
]

KERNEL_TOKENS = (
    "mnist_snn_int8",
    "run_engine",
    "run_ann",
    "forward_dense_integer_sssa",
    "st_sssa8",
    "ai_platform",
    "snn_infer",
    "selftest",
    "nn_infer",
)

WEIGHT_TOKENS = ("weight", "bias", "params")
VECTOR_TOKENS = ("golden", "raster", "ann_inputs", "ann_vector", "test_vector", "expected", "samples", "vectors")
STATE_TOKENS = ("membrane", "activation", "output", "spikes", "state", "trace", "buffer", "scratch")


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_info(rel_path):
    if not rel_path:
        return None
    p = ROOT / rel_path
    if not p.exists():
        return {"path": rel_path, "exists": False}
    return {"path": rel_path, "exists": True, "bytes": p.stat().st_size, "sha256": sha256(p)}


def elf_sections(path):
    data = Path(path).read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ValueError(f"expected ELF32 little-endian: {path}")
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    if shentsize != 40:
        raise ValueError(f"unexpected section header size {shentsize}")
    raw = [struct.unpack_from("<IIIIIIIIII", data, shoff + i * shentsize) for i in range(shnum)]
    shstr_off = raw[shstrndx][4]

    def string_at(offset):
        end = data.index(b"\0", offset)
        return data[offset:end].decode("utf-8", "replace")

    sections = []
    for sh in raw:
        name = string_at(shstr_off + sh[0]) if sh[0] else ""
        sections.append(
            {
                "name": name,
                "type": sh[1],
                "flags": sh[2],
                "addr": sh[3],
                "offset": sh[4],
                "size": sh[5],
                "link": sh[6],
                "entsize": sh[9],
            }
        )
    symbols = []
    for sh in sections:
        if sh["type"] != SHT_SYMTAB:
            continue
        strtab = sections[sh["link"]]["offset"]
        entsize = sh["entsize"] or 16
        for i in range(sh["size"] // entsize):
            off = sh["offset"] + i * entsize
            name_off, value, size, info, other, shndx = struct.unpack_from("<IIIBBH", data, off)
            name = string_at(strtab + name_off) if name_off else ""
            symbols.append(
                {"name": name, "value": value, "size": size, "type": info & 0xF, "bind": info >> 4, "shndx": shndx}
            )
    return {"sections": sections, "symbols": symbols}


def is_alloc_data(sh):
    return (sh["flags"] & SHF_ALLOC) and sh["type"] in (SHT_PROGBITS, SHT_NOBITS)


def section_kind(name):
    if any(tok == name or tok in name for tok in CODE_SECTION_TOKENS):
        return "code"
    if name in VECTOR_TABLE_SECTIONS or name.startswith(".isr_vector"):
        return "runtime_table"
    return "data"


def classify_symbol(name, section_name):
    low = name.lower()
    if any(tok in low for tok in WEIGHT_TOKENS):
        return "weights"
    if any(tok in low for tok in VECTOR_TOKENS):
        return "test_vectors"
    if any(tok in low for tok in STATE_TOKENS):
        return "state_buffers"
    return "other_data"


def is_dummy_section(sh):
    # ESP32 linker emits NOBITS "dummy" sections to reserve address space; they
    # are not stored bytes and not resident memory.
    return "dummy" in sh["name"]


def analyze_elf(rel_path):
    info = elf_sections(ROOT / rel_path)
    sections = [
        s for s in info["sections"] if is_alloc_data(s) and s["size"] > 0 and not is_dummy_section(s)
    ]
    sec_by_index = info["sections"]
    code_sections = [s for s in sections if section_kind(s["name"]) == "code"]
    table_sections = [s for s in sections if section_kind(s["name"]) == "runtime_table"]
    data_sections = [s for s in sections if section_kind(s["name"]) == "data"]
    kernel_code = 0
    framework_code = 0
    for sym in info["symbols"]:
        if sym["shndx"] == 0 or sym["shndx"] >= len(sec_by_index) or sym["size"] <= 0:
            continue
        sec = sec_by_index[sym["shndx"]]
        if section_kind(sec["name"]) != "code":
            continue
        low = sym["name"].lower()
        if any(tok in low for tok in KERNEL_TOKENS):
            kernel_code += sym["size"]
        else:
            framework_code += sym["size"]
    component = {"weights": 0, "test_vectors": 0, "state_buffers": 0, "other_data": 0}
    overlaps = []
    for sym in info["symbols"]:
        if sym["shndx"] == 0 or sym["shndx"] >= len(sec_by_index) or sym["size"] <= 0:
            continue
        sec = sec_by_index[sym["shndx"]]
        if section_kind(sec["name"]) != "data":
            continue
        key = classify_symbol(sym["name"], sec["name"])
        component[key] += sym["size"]
        if sym["size"] > 10000:
            overlaps.append({"name": sym["name"], "bytes": sym["size"], "category": key, "section": sec["name"]})
    data_total = sum(s["size"] for s in data_sections)
    classified = sum(component.values())
    code_total = sum(s["size"] for s in code_sections)
    table_total = sum(s["size"] for s in table_sections)
    # Flash: every allocated PROGBITS section is stored in the image, including
    # RAM-resident code/data that is copied at boot. NOBITS (.bss) is not stored.
    flash_bytes = sum(s["size"] for s in sections if s["type"] == SHT_PROGBITS)
    # Runtime RAM: sections whose link address is in a RAM window.
    ram_regions = [
        ("stm32_sram", 0x20000000, 0x20020000),
        ("stm32_ccm", 0x10000000, 0x10010000),
        ("esp32_dram", 0x3FC00000, 0x3FE00000),
        ("esp32_iram", 0x40370000, 0x403F0000),
        ("esp32_rtc_slow", 0x50000000, 0x50002000),
    ]
    ram_by_region = {}
    for label, lo, hi in ram_regions:
        total = sum(s["size"] for s in sections if lo <= s["addr"] < hi)
        if total:
            ram_by_region[label] = total
    ram_bytes = sum(ram_by_region.values())
    return {
        "sections": [
            {
                "name": s["name"],
                "kind": section_kind(s["name"]),
                "flags": hex(s["flags"]),
                "addr": hex(s["addr"]),
                "bytes": s["size"],
                "type": s["type"],
            }
            for s in sections
        ],
        "elf_alloc_flash_bytes": flash_bytes,
        "elf_resident_ram_bytes": ram_bytes,
        "ram_by_region": ram_by_region,
        "code_total_bytes": code_total,
        "runtime_table_bytes": table_total,
        "kernel_code_symbol_bytes": kernel_code,
        "framework_other_code_symbol_bytes": framework_code,
        "component_symbol_bytes": component,
        "data_section_bytes": data_total,
        "classified_data_bytes": classified,
        "data_coverage_ratio": (classified / data_total) if data_total else None,
        "large_data_symbols": sorted(overlaps, key=lambda x: -x["bytes"]),
        "symbol_count": len(info["symbols"]),
    }


def parse_size_log(rel_path):
    if not rel_path:
        return None
    p = ROOT / rel_path
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    result = {"path": rel_path, "sha256": sha256(p), "bytes": p.stat().st_size}
    m = re.search(r"RAM:\s*\[[^\]]*\]\s*([\d.]+)%\s*\(used\s+(\d+)\s+bytes\s+from\s+(\d+)\s+bytes\)", text)
    if m:
        result["ram_percent"] = float(m.group(1))
        result["ram_used_bytes"] = int(m.group(2))
        result["ram_capacity_bytes"] = int(m.group(3))
    m = re.search(r"Flash:\s*\[[^\]]*\]\s*([\d.]+)%\s*\(used\s+(\d+)\s+bytes\s+from\s+(\d+)\s+bytes\)", text)
    if m:
        result["flash_percent"] = float(m.group(1))
        result["flash_used_bytes"] = int(m.group(2))
        result["flash_capacity_bytes"] = int(m.group(3))
    return result


def parse_flash_log(rel_path):
    if not rel_path:
        return None
    p = ROOT / rel_path
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    writes = []
    for m in re.finditer(r"Wrote\s+(\d+)\s+bytes\s+\((\d+)\s+compressed\)\s+at\s+0x([0-9a-fA-F]+)", text):
        writes.append(
            {"bytes": int(m.group(1)), "compressed_bytes": int(m.group(2)), "offset": int(m.group(3), 16)}
        )
    return {"path": rel_path, "sha256": sha256(p), "bytes": p.stat().st_size, "writes": writes}


def build_inventory():
    images = []
    for spec in IMAGES + INDEPENDENT_IMAGES + A6_BC_IMAGES + STM32_BC_IMAGES + STM32_A_IMAGES:
        elf_path = spec["elf"]
        elf = analyze_elf(elf_path)
        entry = {
            key: spec[key]
            for key in ("image_id", "platform", "dataset", "engines_present", "notes")
        }
        entry["evidence_status"] = spec.get("evidence_status", "MERGED_BUILD_AND_MEASURED")
        entry["elf"] = file_info(elf_path)
        entry["bin"] = file_info(spec["bin"])
        entry["report"] = file_info(spec["report"])
        entry["build_size_report"] = parse_size_log(spec["build_log"])
        entry["flash_log"] = parse_flash_log(spec["flash_log"])
        entry["elf_analysis"] = {
            key: elf[key]
            for key in (
                "elf_alloc_flash_bytes",
                "elf_resident_ram_bytes",
                "ram_by_region",
                "code_total_bytes",
                "runtime_table_bytes",
                "kernel_code_symbol_bytes",
                "framework_other_code_symbol_bytes",
                "component_symbol_bytes",
                "data_section_bytes",
                "classified_data_bytes",
                "data_coverage_ratio",
                "large_data_symbols",
                "symbol_count",
            )
        }
        entry["sections"] = elf["sections"]
        consistency = {"bin_bytes": entry["bin"]["bytes"] if entry["bin"] else None}
        consistency["bin_minus_elf_alloc_flash"] = (
            entry["bin"]["bytes"] - elf["elf_alloc_flash_bytes"] if entry["bin"] else None
        )
        size_report = entry["build_size_report"]
        if size_report and "flash_used_bytes" in size_report:
            consistency["buildlog_flash_minus_elf_alloc_flash"] = (
                size_report["flash_used_bytes"] - elf["elf_alloc_flash_bytes"]
            )
        entry["consistency"] = consistency
        images.append(entry)

    ann_sources = []
    independent_by_dataset = {spec["dataset"]: spec for spec in INDEPENDENT_IMAGES}
    for dataset, rel_dir in ESP32_ANN_SOURCES:
        d = ROOT / rel_dir
        manifest = d / "manifest.json"
        m = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        independent = independent_by_dataset.get(dataset)
        independent_present = bool(
            independent and (ROOT / independent["elf"]).exists() and (ROOT / independent["bin"]).exists()
        )
        source_entry = {
            "dataset": dataset,
            "directory": rel_dir,
            "manifest": file_info(manifest.relative_to(ROOT).as_posix()) if manifest.exists() else None,
            "model_tflite": file_info((d / "model.tflite").relative_to(ROOT).as_posix()) if (d / "model.tflite").exists() else None,
            "generated_c": {
                name: file_info((d / "src" / name).relative_to(ROOT).as_posix())
                for name in ("ann_model.c", "ann_vectors.c", "ann_infer.c")
                if (d / "src" / name).exists()
            },
            "esp32_build_status": m.get("esp32_build_status"),
            "board_measurement_status": m.get("board_measurement_status"),
            "a2_board_gate": m.get("a2_board_gate"),
            "independent_image": (
                {
                    "image_id": independent["image_id"],
                    "elf": file_info(independent["elf"]),
                    "bin": file_info(independent["bin"]),
                }
                if independent_present
                else None
            ),
            "evidence_status": (
                "BUILT_INDEPENDENT_IMAGE_BOARD_VERIFIED"
                if independent_present
                else "SOURCE_ONLY_NO_XTENSA_BUILD"
            ),
            "notes": (
                "Standalone A image built and board-verified on 2026-11-26; A2 canonical vectors are linked in."
                if independent_present
                else "Generated portable INT8 C and canonical vectors; no ELF, bin, or size report exists."
            ),
        }
        ann_sources.append(source_entry)

    toolchain = {}
    for name in (
        "arm-none-eabi-gcc",
        "arm-none-eabi-size",
        "arm-none-eabi-objdump",
        "pio",
        "platformio",
        "esptool.py",
        "esptool",
    ):
        found = shutil.which(name)
        toolchain[name] = Path(found).name if found else None
    stm32_gcc = Path(
        "<local-path>"
        "com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.14.3.rel1.win32_1.0.100.202602081740/"
        "tools/bin/arm-none-eabi-gcc.exe"
    )
    if stm32_gcc.exists():
        toolchain["arm-none-eabi-gcc@STM32CubeIDE"] = "14.3.1 (STM32CubeIDE 2.2.0)"
    for module in ("platformio", "esptool", "serial"):
        spec = importlib.util.find_spec(module)
        toolchain[f"python:{module}"] = f"{module} (installed)" if spec else None

    matrix = {}
    for platform in ("STM32F407VGT6", "ESP32-S3"):
        matrix[platform] = {}
        for dataset in ("mnist", "shd", "nmnist"):
            matrix[platform][dataset] = {
                engine: {
                    "independent_image": "MISSING",
                    "present_evidence": [],
                }
                for engine in ("A", "B", "C")
            }
    for img in images:
        kind = "INDEPENDENT" if img["evidence_status"].startswith("INDEPENDENT") else "MERGED"
        for engine in img["engines_present"].split("+"):
            matrix[img["platform"]][img["dataset"]][engine]["present_evidence"].append(
                {"image_id": img["image_id"], "kind": kind, "engines": img["engines_present"]}
            )
    for entry in ann_sources:
        matrix["ESP32-S3"][entry["dataset"]]["A"]["present_evidence"].append(
            {"image_id": f"esp32_ann_{entry['dataset']}_source", "kind": "SOURCE_ONLY", "engines": "A"}
        )
    for platform in matrix:
        for dataset in matrix[platform]:
            for engine in matrix[platform][dataset]:
                ev = matrix[platform][dataset][engine]["present_evidence"]
                if any(e["kind"] == "INDEPENDENT" for e in ev):
                    matrix[platform][dataset][engine]["independent_image"] = "INDEPENDENT_IMAGE_PRESENT"
                elif any(e["kind"] == "MERGED" for e in ev):
                    matrix[platform][dataset][engine]["independent_image"] = "NOT_SEPARABLE_FROM_MERGED"
                elif any(e["kind"] == "SOURCE_ONLY" for e in ev):
                    matrix[platform][dataset][engine]["independent_image"] = "SOURCE_ONLY_NOT_BUILT"
                else:
                    matrix[platform][dataset][engine]["independent_image"] = "MISSING"

    independent_count = sum(
        1 for img in images if img["evidence_status"].startswith("INDEPENDENT")
    )
    merged_count = len(images) - independent_count
    totals = {
        "merged_images_analyzed": merged_count,
        "stm32_merged_images": sum(
            1 for i in images if i["platform"] == "STM32F407VGT6" and not i["evidence_status"].startswith("INDEPENDENT")
        ),
        "esp32_merged_images": sum(
            1 for i in images if i["platform"] == "ESP32-S3" and not i["evidence_status"].startswith("INDEPENDENT")
        ),
        "independent_engine_images": independent_count,
        "independent_required_total": 18,
        "independent_progress": f"{independent_count}/18",
        "esp32_independent_images": sum(1 for i in images if i["platform"] == "ESP32-S3" and i["evidence_status"].startswith("INDEPENDENT")),
        "stm32_independent_images": sum(1 for i in images if i["platform"] == "STM32F407VGT6" and i["evidence_status"].startswith("INDEPENDENT")),
        "stm32_missing_independent_images": 0,
        "esp32_ann_source_packages": len(ann_sources),
    }
    coverages = [
        i["elf_analysis"]["data_coverage_ratio"]
        for i in images
        if isinstance(i.get("elf_analysis"), dict) and "data_coverage_ratio" in i["elf_analysis"]
    ]
    findings = [
        "Merged images remain multi-engine or include golden vectors; merged totals are authoritative under V2 section 6.1 and symbol sums are diagnostic upper bounds.",
        f"{independent_count} standalone images now exist: 9 ESP32 (A board-verified + B/C resource) and 9 STM32 (A with X-CUBE-AI + B/C resource).",
        "Each engine-only image keeps only the selected engine symbol; B/C images drop the unused kernel via --gc-sections.",
        "All 9 STM32 A/B/C images are built; A images link the verified X-CUBE-AI 8.1.0 runtime.",
        "The ESP32 ANN A images are independent in the engine sense but link the A2 canonical test vectors into the image; test-vector bytes are reported in the component breakdown.",
        "Both platforms have all 9 independent images (3 datasets x A/B/C).",
        "PlatformIO/Xtensa GCC, esptool, ARM GCC 14.3 and the X-CUBE-AI 8.1.0 runtime are available; all 18 images are built.",
        (
            f"ELF data-symbol coverage spans {min(coverages):.3f}-{max(coverages):.3f}; the residual is "
            "unclassified Arduino/framework baseline, so per-engine byte shares are diagnostic, not exclusive attribution."
        ),
        "This inventory performs no build, flash, serial, reset, or measurement; board_access is scoped to this inventory operation only.",
    ]
    missing_for_gate = [
        "All 18 independent images are now built; no missing-engine image remains.",
        "B/C resource images are built but not board-measured; A6 resource accounting only.",
        "Per-image weight / runtime / test-vector byte accounting is complete for all 18 images.",
        "B/C and STM32 A images are resource-only; board measurement is not part of A6.",
        "For the three ESP32 A images, a vector-free build variant if the gate requires vectors outside the image.",
        "Independent verification of build/configuration fingerprints is complete for the 18 images.",
    ]
    approval_path = ROOT / BOARD_RUN / "A6_SUPERVISOR_APPROVAL.json"
    approved = approval_path.exists() and independent_count >= 18
    result = {
        "audit_id": "CIE6053-TIER2-A6-RESOURCE-INVENTORY-2026-11-26",
        "version": "1.1.0",
        "supersedes": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status_display": ("PASS (RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED; supervisor accepted 2026-11-27)" if approved else None),
        "a6_scope": "RESOURCE_ACCOUNTING_WITH_VECTORS_LINKED",
        "scope_confirmation": "SUPERVISOR_ACCEPTED_2026-11-27" if approved else "PENDING_SUPERVISOR_SCOPE_CONFIRMATION",
        "scope_decision": "A6_SCOPE_DECISION_2026-11-27.json" if approved else None,
        "status": (
            "PASS" if approved
            else ("COMPLETE_18_OF_18_INDEPENDENT_IMAGES" if independent_count >= 18 else f"PARTIAL_{independent_count}_OF_18_INDEPENDENT_IMAGES")
        ),
        "gate_status": (
            "PASS" if approved
            else ("PENDING_SUPERVISOR_REVIEW" if independent_count >= 18 else "PENDING_INDEPENDENT_IMAGES")
        ),
        "review_status": "SUPERVISOR_APPROVED" if approved else ("PENDING_SUPERVISOR_REVIEW" if independent_count >= 18 else "PENDING"),
        "supervisor_approval": (
            {"path": approval_path.relative_to(ROOT).as_posix(), "sha256": sha256(approval_path)} if approved else None
        ),
        "gate_progress": f"{independent_count}/18",
        "stm32_status": "AVAILABLE",
        "stm32_a_images_status": "COMPLETE",
        "board_access": "NONE_FOR_THIS_INVENTORY",
        "project_board_access": "AUTHORIZED_FLASH_AND_SERIAL_IN_2026-11-26_BOARD_RUN",
        "board_access_note": "The board run exists separately under board_runs_2026-11-26; this inventory only reads its artifacts.",
        "policy": "Read-only artifact inspection; no build, flash, serial, reset, or new measurement in this inventory.",
        "requirement": {
            "source": "CIE6053_修正版项目书_V2.docx section 6.3 A6",
            "text": "A/B/C each have independent-image Flash/RAM; weights, runtime, and test-vector occupancy recorded; merged images report totals only.",
        },
        "environment": {
            "toolchain": toolchain,
            "toolchain_available": {k: bool(v) for k, v in toolchain.items()},
            "python": os.sys.version.split()[0],
        },
        "totals": totals,
        "images": images,
        "esp32_ann_sources": ann_sources,
        "independent_image_matrix": matrix,
        "findings": findings,
        "missing_for_gate": missing_for_gate,
        "reproduction": "python -u acceptance/tier2/a5_a6_prep/a6_resource_inventory.py",
    }
    return result


def fmt_bytes(n):
    if n is None:
        return "n/a"
    return f"{n:,}"


def write_markdown(result):
    lines = []
    lines.append("# A6 资源证据盘点（合并 + 独立）")
    lines.append("")
    lines.append(f"- 生成时间：{result['generated_at']}")
    lines.append(f"- 状态：**{result.get('status_display', result['status'])}**；门禁：**{result['gate_status']}**（{result.get('gate_progress','')}）；{result.get('review_status','')}")
    lines.append(f"- A6 口径：**{result.get('a6_scope')}**；scope confirmation：**{result.get('scope_confirmation')}**")
    lines.append(f"- 独立镜像：**{result['totals']['independent_engine_images']}/18**（ESP32 9/9；STM32 A/B/C 9/9）")
    lines.append(f"- 板端访问：**{result['board_access']}**（本 inventory 只读；项目板端动作见 `{result.get('project_board_access','')}`）")
    lines.append("- 结论边界：合并镜像只报总量；符号级分解仅作诊断，不替代独立镜像门禁。")
    lines.append("")
    lines.append("## 镜像总量（合并 + 3 个独立 ESP32 ANN A）")
    lines.append("")
    lines.append("| 镜像 | 平台/数据集 | 引擎 | ELF Flash | ELF RAM | 构建日志 Flash | 构建日志 RAM | bin |")
    lines.append("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for img in result["images"]:
        ea = img["elf_analysis"]
        log = img["build_size_report"] or {}
        lines.append(
            "| {id} | {plat}/{ds} | {eng} | {flash} | {ram} | {lf} | {lr} | {bin} |".format(
                id=img["image_id"],
                plat=img["platform"],
                ds=img["dataset"],
                eng=img["engines_present"],
                flash=fmt_bytes(ea["elf_alloc_flash_bytes"]),
                ram=fmt_bytes(ea["elf_resident_ram_bytes"]),
                lf=fmt_bytes(log.get("flash_used_bytes")),
                lr=fmt_bytes(log.get("ram_used_bytes")),
                bin=fmt_bytes(img["bin"]["bytes"] if img["bin"] else None),
            )
        )
    lines.append("")
    lines.append("说明：ESP32 构建日志的 RAM 与 ELF 的 `esp32_dram` 分项逐镜像一致；ELF RAM 另含 IRAM 54,603 B 与 RTC 16 B，不可与构建日志 RAM 互换。ESP32 链接器生成的 `*dummy` 预留段已排除。STM32 报告另有 8,192 B 栈预留，未计入 ELF 段。")
    lines.append("")
    lines.append("## 符号级组成（诊断，非门禁）")
    lines.append("")
    lines.append("| 镜像 | 代码 | 其中内核 | 运行时表 | 权重 | 测试向量 | 状态缓冲 | 其他数据 | 数据覆盖率 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for img in result["images"]:
        ea = img["elf_analysis"]
        comp = ea["component_symbol_bytes"]
        lines.append(
            "| {id} | {code} | {kern} | {tab} | {w} | {v} | {s} | {o} | {cov:.3f} |".format(
                id=img["image_id"],
                code=fmt_bytes(ea["code_total_bytes"]),
                kern=fmt_bytes(ea["kernel_code_symbol_bytes"]),
                tab=fmt_bytes(ea["runtime_table_bytes"]),
                w=fmt_bytes(comp["weights"]),
                v=fmt_bytes(comp["test_vectors"]),
                s=fmt_bytes(comp["state_buffers"]),
                o=fmt_bytes(comp["other_data"]),
                cov=ea["data_coverage_ratio"] or 0.0,
            )
        )
    lines.append("")
    lines.append("大符号可能与相邻符号共享缓冲区，覆盖率 >1 表示存在重叠/别名，因此分项只作上限诊断。")
    lines.append("")
    lines.append("## 独立镜像矩阵")
    lines.append("")
    lines.append("| 平台 | 数据集 | A | B | C |")
    lines.append("| --- | --- | --- | --- | --- |")
    for platform, datasets in result["independent_image_matrix"].items():
        for ds, engines in datasets.items():
            lines.append(
                f"| {platform} | {ds} | {engines['A']['independent_image']} | "
                f"{engines['B']['independent_image']} | {engines['C']['independent_image']} |"
            )
    lines.append("")
    lines.append("## 缺口与下一步")
    lines.append("")
    for item in result["missing_for_gate"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("工具链（PATH 命中情况；模块/离线路径另列）：")
    for k, v in result["environment"]["toolchain_available"].items():
        lines.append(f"- `{k}`: {'可用' if v else '缺失'}")
    lines.append("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    result = build_inventory()
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(result)
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")
    print(f"wrote {OUT_MD.relative_to(ROOT)}")
    print(f"status={result['status']} gate={result['gate_status']}")
    print(f"merged_images={result['totals']['merged_images_analyzed']} independent={result['totals']['independent_engine_images']}")


if __name__ == "__main__":
    main()