#!/usr/bin/env python3
"""Build the A5/A6 evidence index and re-verify frozen hash chains (read-only)."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
OUT_JSON = OUT_DIR / "evidence_index.json"

FROZEN_ARTIFACTS = [
    ("CIE6053_修正版项目书_V2.docx", "execution baseline document"),
    ("acceptance/phase1/protocol_v1.1.json", "Phase 1 protocol v1.1"),
    ("acceptance/phase1/numeric_parity.json", "Phase 1 numerical parity evidence"),
    ("acceptance/phase1/conflict_register.json", "Phase 1 conflict register"),
    ("acceptance/phase1/log_audit.json", "Phase 1 raw log audit"),
    ("phase1_acceptance_2026-11-26/phase1_report.md", "Phase 1 gate report"),
    ("phase1_acceptance_2026-11-26/evidence_manifest.json", "Phase 1 delivery evidence manifest"),
    ("phase1_acceptance_2026-11-26/delivery_verification.json", "Phase 1 delivery verification"),
    ("acceptance/tier2/tier2_plan.md", "Tier 2 plan and gate status"),
    ("acceptance/tier2/tier2_validation.json", "Tier 2 desktop validation"),
    ("acceptance/tier2/tier2_evidence_manifest.json", "Tier 2 evidence manifest"),
    ("acceptance/tier2/esp32_ann_validation.json", "A2 ESP32 ANN desktop validation"),
    ("acceptance/tier2/a4_full_accuracy/validation_report.json", "A4 full-split validation"),
    ("acceptance/tier2/a4_full_accuracy/manifest.json", "A4 manifest"),
    ("acceptance/tier2/a4_full_accuracy/evidence_manifest.json", "A4 evidence manifest"),
    ("acceptance/tier2/quantization_semantics_discrepancy.json", "Quantization semantics audit"),
]

FOCUSED_SOURCES = [
    ("handoff/artifacts/stm32_ann_density_results/summary.csv", "STM32 MNIST A/B/C low-density summary"),
    ("handoff/artifacts/stm32_ann_density_results/cycles.csv", "STM32 MNIST low-density raw cycles"),
    ("handoff/artifacts/stm32_crossover_results/layouts.csv", "STM32 MNIST high-density B/C layouts"),
    ("handoff/artifacts/stm32_crossover_results/cycles.csv", "STM32 MNIST high-density raw cycles"),
    ("handoff/artifacts/stm32_shd_results/summary.csv", "STM32 SHD A/B/C summary"),
    ("handoff/artifacts/stm32_nmnist_results/summary.csv", "STM32 N-MNIST A/B/C summary"),
    ("handoff/artifacts/stm32_three_engine_results/summary.csv", "STM32 MNIST three-engine summary"),
    ("esp32/esp32_snn/results/cross_platform_samples.csv", "ESP32 MNIST B/C per-case summary"),
    ("esp32/esp32_snn/results/cycles.csv", "ESP32 MNIST raw cycles"),
    ("esp32_events/projects/shd/results/samples.csv", "ESP32 SHD B/C per-case summary"),
    ("esp32_events/projects/shd/results/cycles.csv", "ESP32 SHD raw cycles"),
    ("esp32_events/projects/nmnist/results/samples.csv", "ESP32 N-MNIST B/C per-case summary"),
    ("esp32_events/projects/nmnist/results/cycles.csv", "ESP32 N-MNIST raw cycles"),
    ("handoff/artifacts/stm32_three_engine/stm32_snn_selftest.elf", "STM32 MNIST merged A/B/C ELF"),
    ("handoff/artifacts/stm32_snn_selftest/stm32_snn_selftest.elf", "STM32 MNIST merged B/C ELF"),
    ("handoff/artifacts/stm32_snn_crossover/stm32_snn_selftest.elf", "STM32 MNIST merged B/C crossover ELF"),
    ("handoff/artifacts/stm32_ann_density_sweep/stm32_snn_selftest.elf", "STM32 MNIST merged A/B/C sweep ELF"),
    ("handoff/artifacts/stm32_shd_benchmark/stm32_snn_selftest.elf", "STM32 SHD merged A/B/C ELF"),
    ("handoff/artifacts/stm32_nmnist_benchmark/stm32_snn_selftest.elf", "STM32 N-MNIST merged A/B/C ELF"),
    ("esp32/esp32_snn/firmware/firmware.elf", "ESP32 MNIST merged B/C ELF"),
    ("esp32/esp32_snn/firmware/firmware.bin", "ESP32 MNIST merged B/C image"),
    ("esp32/esp32_snn/build.log", "ESP32 MNIST build size report"),
    ("esp32/esp32_snn/firmware/flash.log", "ESP32 MNIST flash log"),
    ("esp32/esp32_snn/refinement/firmware/firmware.elf", "ESP32 MNIST refinement merged B/C ELF"),
    ("esp32_events/projects/shd/firmware/firmware.elf", "ESP32 SHD merged B/C ELF"),
    ("esp32_events/projects/shd/firmware/firmware.bin", "ESP32 SHD merged B/C image"),
    ("esp32_events/projects/shd/build.log", "ESP32 SHD build size report"),
    ("esp32_events/projects/shd/firmware/flash.log", "ESP32 SHD flash log"),
    ("esp32_events/projects/nmnist/firmware/firmware.elf", "ESP32 N-MNIST merged B/C ELF"),
    ("esp32_events/projects/nmnist/firmware/firmware.bin", "ESP32 N-MNIST merged B/C image"),
    ("esp32_events/projects/nmnist/build.log", "ESP32 N-MNIST build size report"),
    ("esp32_events/projects/nmnist/firmware/flash.log", "ESP32 N-MNIST flash log"),
    ("acceptance/tier2/esp32_ann/mnist/manifest.json", "ESP32 ANN MNIST export manifest"),
    ("acceptance/tier2/esp32_ann/shd/manifest.json", "ESP32 ANN SHD export manifest"),
    ("acceptance/tier2/esp32_ann/nmnist/manifest.json", "ESP32 ANN N-MNIST export manifest"),
    ("acceptance/tier2/esp32_ann/mnist/model.tflite", "ESP32 ANN MNIST frozen model"),
    ("acceptance/tier2/esp32_ann/shd/model.tflite", "ESP32 ANN SHD frozen model"),
    ("acceptance/tier2/esp32_ann/nmnist/model.tflite", "ESP32 ANN N-MNIST frozen model"),
    ("acceptance/tier2/a5_a6_prep/a5_provisional_calibration.json", "A5 provisional fit output"),
    ("acceptance/tier2/a5_a6_prep/a6_resource_inventory.json", "A6 state-driven inventory output"),
    ("acceptance/tier2/a5_a6_prep/HISTORICAL_SNAPSHOTS.json", "Pre-amendment 2026-11-26 report snapshots"),
    ("acceptance/tier2/a5_a6_prep/SUPERVISOR_SIGNOFF_2026-11-27.json", "Supervisor sign-off: analysis only"),
    ("acceptance/tier2/a5_a6_prep/AUDIT_FINDINGS_2026-11-26.md", "F-1–F-5 disposition record"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/mnist/firmware.elf", "ESP32 ANN MNIST independent ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/shd/firmware.elf", "ESP32 ANN SHD independent ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/nmnist/firmware.elf", "ESP32 ANN N-MNIST independent ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/mnist_selftest_6rounds.json", "ESP32 MNIST ANN six-round board result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/shd_selftest_6rounds.json", "ESP32 SHD ANN six-round board result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/nmnist_selftest_6rounds.json", "ESP32 N-MNIST ANN six-round board result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/mnist_flash_report.json", "ESP32 MNIST ANN flash verification"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/abc_mnist_result.json", "ESP32 MNIST interleaved A/B/C result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/abc_mnist_serial.log", "ESP32 MNIST interleaved A/B/C raw serial log"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/abc_mnist/firmware.elf", "ESP32 MNIST combined A/B/C ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/shd_flash_report.json", "ESP32 SHD ANN flash verification"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/abc_shd_result.json", "ESP32 SHD interleaved A/B/C result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/abc_shd_serial.log", "ESP32 SHD interleaved A/B/C raw serial log"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/abc_shd/firmware.elf", "ESP32 SHD combined A/B/C ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/nmnist_flash_report.json", "ESP32 N-MNIST ANN flash verification"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/board_ann_summary.json", "ESP32 ANN board summary"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/flash_backup/backup_manifest.json", "ESP32 flash backup metadata"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A2_INTERLEAVED_REPORT.json", "A2 interleaved A/B/C report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A2_INTERLEAVED_REPORT.md", "A2 interleaved A/B/C report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A2_SUPERVISOR_APPROVAL.json", "Supervisor A2_full PASS approval"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_REPORT.json", "A3 control-point report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_REPORT.md", "A3 control-point report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_ESP32.json", "ESP32 A3 control-point measurement"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_shd.json", "ESP32 SHD A3 control-point measurement"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_nmnist.json", "ESP32 N-MNIST A3 control-point measurement"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_GRID_REPORT.json", "ESP32 14-point A3 grid report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_GRID_REPORT.md", "ESP32 14-point A3 grid report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_SCAN_REPORT.json", "ESP32 A3 fine-scan report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_SCAN_REPORT.md", "ESP32 A3 fine-scan report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_REPORT.json", "ESP32 A4 variable-T report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_REPORT.md", "ESP32 A4 variable-T report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_mnist.json", "ESP32 MNIST A4 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_shd.json", "ESP32 SHD A4 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_nmnist.json", "ESP32 N-MNIST A4 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_mnist.csv", "ESP32 MNIST A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_shd.csv", "ESP32 SHD A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_nmnist.csv", "ESP32 N-MNIST A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/STM32_STATUS.json", "Current STM32 AVAILABLE status"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/backup_manifest.json", "STM32 flash backup metadata"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_REPORT.json", "STM32 A3 report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_REPORT.md", "STM32 A3 report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_DUAL_PLATFORM_REPORT.json", "A3 dual-platform evidence report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_mnist.json", "STM32 MNIST A3 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_shd.json", "STM32 SHD A3 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_nmnist.json", "STM32 N-MNIST A3 result"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_nmnist_fine.json", "STM32 N-MNIST fine scan"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a3_mnist.csv", "STM32 MNIST A3 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a3_shd.csv", "STM32 SHD A3 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a3_nmnist.csv", "STM32 N-MNIST A3 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a3fine_nmnist.csv", "STM32 N-MNIST fine CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_REPORT.json", "STM32 A4 report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_REPORT.md", "STM32 A4 report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_DUAL_PLATFORM_REPORT.json", "A4 dual-platform evidence report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_mnist.json", "STM32 MNIST A4"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_shd.json", "STM32 SHD A4"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_nmnist.json", "STM32 N-MNIST A4"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_mnist.csv", "STM32 MNIST A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_shd.csv", "STM32 SHD A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_nmnist.csv", "STM32 N-MNIST A4 CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a4_mnist.json", "STM32 A4 MNIST build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a4_shd.json", "STM32 A4 SHD build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a4_nmnist.json", "STM32 A4 N-MNIST build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_mnist_b/stm32_a6.elf", "STM32 MNIST B-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_mnist_c/stm32_a6.elf", "STM32 MNIST C-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_shd_b/stm32_a6.elf", "STM32 SHD B-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_shd_c/stm32_a6.elf", "STM32 SHD C-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_nmnist_b/stm32_a6.elf", "STM32 N-MNIST B-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_nmnist_c/stm32_a6.elf", "STM32 N-MNIST C-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_mnist_a/stm32_a6.elf", "STM32 MNIST A-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_shd_a/stm32_a6.elf", "STM32 SHD A-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a6_nmnist_a/stm32_a6.elf", "STM32 N-MNIST A-only ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a6_mnist_a.json", "STM32 MNIST A build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a6_shd_a.json", "STM32 SHD A build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a6_nmnist_a.json", "STM32 N-MNIST A build"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_mnist.json", "ESP32 MNIST fine scan"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_shd.json", "ESP32 SHD fine scan"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_nmnist.json", "ESP32 N-MNIST fine scan"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3fine_mnist.csv", "ESP32 MNIST fine-scan CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3fine_shd.csv", "ESP32 SHD fine-scan CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3fine_nmnist.csv", "ESP32 N-MNIST fine-scan CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_mnist.json", "ESP32 MNIST 14-point grid"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_shd.json", "ESP32 SHD 14-point grid"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_nmnist.json", "ESP32 N-MNIST 14-point grid"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3grid_mnist.csv", "ESP32 MNIST full-grid CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3grid_shd.csv", "ESP32 SHD full-grid CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3grid_nmnist.csv", "ESP32 N-MNIST full-grid CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a3_esp32_control_serial.log", "ESP32 A3 raw serial log"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a3_esp32_control/firmware.elf", "ESP32 A3 control firmware ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_ESP32.json", "ESP32 A5 K0-K5 analysis"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_ESP32.md", "ESP32 A5 K0-K5 report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_LAYOUT_MODEL_ESP32.json", "Layout-aware model v0.1.0 report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_LAYOUT_MODEL_ESP32.md", "Layout-aware model v0.1.0 report (Markdown)"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_STM32.json", "STM32 A5 K0-K5 analysis"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_STM32.md", "STM32 A5 K0-K5 report"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/a5_microkernel_stm32.csv", "STM32 A5 combined CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A5_MICRO_mnist.json", "STM32 MNIST A5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A5_MICRO_shd.json", "STM32 SHD A5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A5_MICRO_nmnist.json", "STM32 N-MNIST A5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_SUPERVISOR_APPROVAL.json", "A3 supervisor approval"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_SUPERVISOR_APPROVAL.json", "A4 supervisor approval"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/a5_microkernel_esp32.csv", "ESP32 A5 combined microkernel CSV"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICRO_mnist.json", "ESP32 MNIST K0-K5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICRO_shd.json", "ESP32 SHD K0-K5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICRO_nmnist.json", "ESP32 N-MNIST K0-K5 capture"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_mnist_b/firmware.elf", "ESP32 MNIST B-only resource ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_mnist_c/firmware.elf", "ESP32 MNIST C-only resource ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_shd_b/firmware.elf", "ESP32 SHD B-only resource ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_shd_c/firmware.elf", "ESP32 SHD C-only resource ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_nmnist_b/firmware.elf", "ESP32 N-MNIST B-only resource ELF"),
    ("acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/firmware/a6_nmnist_c/firmware.elf", "ESP32 N-MNIST C-only resource ELF"),
]


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_entry(rel, role):
    p = ROOT / rel
    return {
        "path": rel,
        "role": role,
        "exists": p.exists(),
        "bytes": p.stat().st_size if p.exists() else None,
        "sha256": sha256(p) if p.exists() else None,
    }


def verify_manifest(rel):
    p = ROOT / rel
    m = json.loads(p.read_text(encoding="utf-8"))
    files = m.get("files", [])
    missing = []
    mismatch = []
    total = 0
    for entry in files:
        fp = ROOT / entry["path"].replace("\\", "/")
        if not fp.exists():
            missing.append(entry["path"])
            continue
        total += entry.get("bytes", 0)
        if fp.stat().st_size != entry.get("bytes") or sha256(fp) != entry.get("sha256"):
            mismatch.append(entry["path"])
    return {
        "path": rel,
        "sha256": sha256(p),
        "declared_files": len(files),
        "verified_files": len(files) - len(missing) - len(mismatch),
        "missing": missing[:20],
        "missing_count": len(missing),
        "mismatch": mismatch[:20],
        "mismatch_count": len(mismatch),
        "declared_bytes": total,
        "status": "PASS" if not missing and not mismatch else "FAIL",
    }


def main():
    frozen = [file_entry(p, role) for p, role in FROZEN_ARTIFACTS]
    focused = [file_entry(p, role) for p, role in FOCUSED_SOURCES]
    phase1_manifest = verify_manifest("phase1_acceptance_2026-11-26/evidence_manifest.json")
    tier2_manifest = verify_manifest("acceptance/tier2/tier2_evidence_manifest.json")

    a2 = json.loads((ROOT / "acceptance/tier2/esp32_ann_validation.json").read_text(encoding="utf-8"))
    a4 = json.loads((ROOT / "acceptance/tier2/a4_full_accuracy/validation_report.json").read_text(encoding="utf-8"))
    quant = json.loads((ROOT / "acceptance/tier2/quantization_semantics_discrepancy.json").read_text(encoding="utf-8"))
    tier2 = json.loads((ROOT / "acceptance/tier2/tier2_validation.json").read_text(encoding="utf-8"))

    shd_boundary = next(
        (ds.get("runtime_boundary") for ds in a4["datasets"].values() if ds.get("runtime_boundary")),
        None,
    )
    a5 = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/a5_provisional_calibration.json").read_text(encoding="utf-8"))
    a6 = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/a6_resource_inventory.json").read_text(encoding="utf-8"))
    board = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/board_ann_summary.json").read_text(encoding="utf-8"))
    a2_interleaved = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A2_INTERLEAVED_REPORT.json").read_text(encoding="utf-8"))
    a3 = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_CONTROL_REPORT.json").read_text(encoding="utf-8"))
    micro = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_ESP32.json").read_text(encoding="utf-8"))
    layout_model = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_LAYOUT_MODEL_ESP32.json").read_text(encoding="utf-8"))
    grid = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FULL_GRID_REPORT.json").read_text(encoding="utf-8"))
    fine = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A3_FINE_SCAN_REPORT.json").read_text(encoding="utf-8"))
    a4_esp32 = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A4_ESP32_REPORT.json").read_text(encoding="utf-8"))
    stm32_status = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/STM32_STATUS.json").read_text(encoding="utf-8"))
    a3stm = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_STM32_REPORT.json").read_text(encoding="utf-8"))
    a4stm = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_STM32_REPORT.json").read_text(encoding="utf-8"))
    a4dual = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A4_DUAL_PLATFORM_REPORT.json").read_text(encoding="utf-8"))
    a5stm = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/A5_MICROKERNEL_STM32.json").read_text(encoding="utf-8"))
    dual = json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/A3_DUAL_PLATFORM_REPORT.json").read_text(encoding="utf-8"))
    a5_fc = a5["frozen_control_check"]
    claims = {
        "phase1_gate": "PASS",
        "phase1_d05_valid_control_interval": list(a5_fc["frozen_control_interval"]),
        "phase1_d05_invalidated_interval": [0.9994898, 0.9995408],
        "a5_version": a5["version"],
        "a5_measurements_in_frozen_control_interval": a5_fc["measurements_in_frozen_control_interval"],
        "a5_measurements_in_invalidated_interval": a5_fc["measurements_in_invalidated_interval"],
        "a5_superseded_brackets": a5_fc["superseded_brackets"],
        "a5_usable_bracket_series": a5_fc["series_with_usable_bracket_over_control_interval"],
        "a5_all_series_claim_allowed": a5["key_interval_summary"]["all_series_claim_allowed"],
        "a5_esp32_ann_slope": a5["ann_fit"]["esp32"]["aA_cycles_per_synapse"],
        "a5_esp32_ann_cA": a5["ann_fit"]["esp32"]["cA_cycles"],
        "a5_esp32_ann_cA_status": a5["ann_fit"]["esp32"]["cA_status"],
        "a5_cross_platform_boundary_present": bool(a5.get("cross_platform_boundary")),
        "a6_version": a6["version"],
        "a6_status": a6["status"],
        "a6_independent_progress": a6["totals"]["independent_progress"],
        "a6_independent_count": a6["totals"]["independent_engine_images"],
        "board_mac": board["board"]["mac"],
        "board_backup_sha256": board["backup"]["sha256"],
        "board_selftest_gate": board["gates"]["A_ann_board_selftest"],
        "a2_board_pairing_status": a2_interleaved["board_pairing_status"],
        "a2_full": a2_interleaved.get("A2_full"),
        "a2_historical_full": a2_interleaved.get("historical_A2_full"),
        "a2_timing_status": a2_interleaved.get("timing_hygiene", {}).get("status"),
        "a2_review_status": a2_interleaved["review_status"],
        "a2_supervisor_approval": bool(a2_interleaved.get("supervisor_approval")),
        "a2_esp32_rounds": {d: a2_interleaved["esp32"][d]["rounds"] for d in ("mnist", "shd", "nmnist")},
        "a2_esp32_samples": {d: a2_interleaved["esp32"][d]["samples"] for d in ("mnist", "shd", "nmnist")},
        "a3_status": a3["A3_status"],
        "a3_esp32_crossing_bracket": a3["esp32_datasets"]["mnist"]["crossing_bracket"],
        "a3_shd_bracket": a3["esp32_datasets"]["shd"]["crossing_bracket"],
        "a3_nmnist_bracket": a3["esp32_datasets"]["nmnist"]["crossing_bracket"],
        "a3_stm32_historical_status": a3["stm32"]["status"],
        "a3_stm32_current_status": stm32_status["status"],
        "a3_esp32_14_point_grid": grid["ESP32_14_POINT_GRID"],
        "a3_esp32_fine_scan": grid["ESP32_A3_FINE_SCAN"],
        "a3_esp32_full": grid["ESP32_A3_FULL"],
        "a3_esp32_fine_scan": fine["ESP32_A3_FINE_SCAN"],
        "a3_fine_mnist_stable": fine["datasets"]["mnist"]["stable"],
        "a3_fine_shd_stable": fine["datasets"]["shd"]["stable"],
        "a3_fine_nmnist_stable": fine["datasets"]["nmnist"]["stable"],
        "a4_esp32_variable_t": a4_esp32["ESP32_A4_VARIABLE_T"],
        "a4_board_timing_esp32": a4_esp32["A4_board_timing_ESP32"],
        "a4_full": a4_esp32["A4_full"],
        "a4_bc_status_by_dataset": a4_esp32.get("BC_ratios_by_dataset"),
        "stm32_current_status": stm32_status["status"],
        "stm32_dpidr": stm32_status["swd"]["dpidr"],
        "stm32_backup_sha256": stm32_status["backup"]["sha256"],
        "a3_stm32": a3stm["A3_STM32"],
        "a3_dual_platform": dual["A3_dual_platform_status"],
        "a4_stm32_variable_t": a4stm["A4_STM32_VARIABLE_T"],
        "a4_dual_platform": a4dual["A4_dual_status"],
        "a6_stm32_independent_images": a6["totals"]["stm32_independent_images"],
        "a6_stm32_a_status": a6.get("stm32_a_images_status"),
        "a6_complete_18": a6["totals"]["independent_engine_images"] == 18,
        "a6_ai_runtime_sha256": json.loads((ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/stm32/build_a6_mnist_a.json").read_text(encoding="utf-8"))["ai_runtime"]["sha256"],
        "a5_microkernel_status": micro["A5_status"],
        "a5_microkernel_model_adequate": micro["model_adequate_all_datasets"],
        "a5_microkernel_stm32_historical_status": micro["stm32_status"],
        "a5_microkernel_stm32_current_status": stm32_status["status"],
        "a5_microkernel_stm32_measured": "MEASURED" in (a5.get("microkernel_stm32_status") or ""),
        "a5_layout_model_version": layout_model["model_version"],
        "a5_layout_model_status": layout_model["status"],
        "a5_layout_model_stable": layout_model["stability"]["stable"],
        "a2_cases": a2["totals"]["cases"],
        "a2_cases_is_350": a2["totals"]["cases"] == 350,
        "a2_default_generic_differences": a2["totals"]["default_vs_generic_output_element_differences"],
        "a4_cases": a4["totals"]["cases"],
        "a4_cases_is_49056": a4["totals"]["cases"] == 49056,
        "a4_default_generic_output_element_differences": a4["totals"]["default_vs_generic_output_element_differences"],
        "a4_generic_reference_differences": a4["totals"]["generic_vs_integer_reference_output_element_differences"],
        "shd_boundary_present": shd_boundary is not None,
        "shd_boundary": shd_boundary,
        "single_q31_rounding": quant["decision"]["acceptance_reference"] == "single q31 product rounding",
        "a2_scope_expanded": quant["decision"]["a2_scope_expanded"],
        "a2_c_runtime": quant["decision"]["a2_c_runtime"],
        "tier2_gate_status": tier2["gate_status"],
        "board_access": {
            "tier2": tier2.get("board_access")
            or ("NONE" if "no board access" in tier2.get("scope", "") else None),
            "a2": a2.get("board_access"),
            "a4": a4.get("board_access"),
        },
    }
    index = {
        "index_id": "CIE6053-TIER2-A5-A6-EVIDENCE-INDEX-2026-11-26",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "board_access": "NONE_FOR_THIS_INDEX",
        "project_board_access": "AUTHORIZED_FLASH_AND_SERIAL_IN_2026-11-26_BOARD_RUN",
        "board_access_note": "This index reads artifacts only; the authorized device work is recorded under board_runs_2026-11-26.",
        "policy": "Read-only artifact hashing; no new build, flash, serial, reset, or measurement.",
        "frozen_manifests": {"phase1": phase1_manifest, "tier2": tier2_manifest},
        "frozen_artifacts": frozen,
        "focused_sources": focused,
        "claims_checked": claims,
        "focused_sources_missing": [e["path"] for e in focused if not e["exists"]],
        "status": "PASS"
        if phase1_manifest["status"] == "PASS"
        and tier2_manifest["status"] == "PASS"
        and not any(not e["exists"] for e in focused)
        else "FAIL",
    }
    OUT_JSON.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")
    print(
        f"phase1_manifest={phase1_manifest['status']} ({phase1_manifest['verified_files']}/{phase1_manifest['declared_files']}) "
        f"tier2_manifest={tier2_manifest['status']} ({tier2_manifest['verified_files']}/{tier2_manifest['declared_files']})"
    )
    print(f"focused_sources={len(focused)} missing={len(index['focused_sources_missing'])} status={index['status']}")


if __name__ == "__main__":
    main()
