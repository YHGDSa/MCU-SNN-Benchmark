"""Recompute published 2026-11-27 cycle ratios from the selected capture CSVs."""

from pathlib import Path
from statistics import median

from accept_new_board_data import FINAL, median_pair_pairs, read_rows


CAPTURES = Path(__file__).resolve().parent / "captures"


def main():
    rows = {gate: read_rows(CAPTURES / name, kind) for gate, (name, kind) in FINAL.items()}
    expected_counts = (720, 1440, 408, 408, 120, 120)
    if tuple(map(len, rows.values())) != expected_counts:
        raise ValueError("Unexpected capture row counts")

    a2 = [row for row in rows["A2"] if row["mode"] == "interleaved"]
    paired = median_pair_pairs(a2, ("sample",), "C", "B")
    a2_ratio = median(c / b for c, b in paired)
    print(f"A2 SHD C/B: {a2_ratio:.6f} (conditional timing)")
    if len(paired) != 20 or round(a2_ratio, 6) != 0.285651:
        raise ValueError("A2 SHD result differs from the final acceptance report")

    expected = {4: 0.760139, 8: 0.689394, 16: 0.446144, 25: 0.284669}
    for steps, accepted in expected.items():
        selected = [row for row in rows["A4"] if row["T"] == steps]
        pairs = median_pair_pairs(selected, ("sample",), "C", "B")
        ratio = median(c / b for c, b in pairs)
        print(f"A4 SHD T={steps:2} C/B: {ratio:.6f} (conditional timing)")
        if len(pairs) != 20 or round(ratio, 6) != accepted:
            raise ValueError(f"A4 T={steps}: result differs from the final acceptance report")

    portable, xcube = (rows[key] for key in ("STM32_PORTABLE", "STM32_XCUBE"))
    sample_ids = {row["sample"] for row in portable}
    if len(sample_ids) != 20 or sample_ids != {row["sample"] for row in xcube}:
        raise ValueError("STM32 sample pairs differ from the final acceptance report")
    ratio = median(row["cycles"] for row in portable) / median(row["cycles"] for row in xcube)
    print(f"STM32 portable / X-CUBE-AI: {ratio:.6f} (runtime comparison only)")
    if round(ratio, 6) != 3.280849:
        raise ValueError("STM32 result differs from the final acceptance report")


if __name__ == "__main__":
    main()
