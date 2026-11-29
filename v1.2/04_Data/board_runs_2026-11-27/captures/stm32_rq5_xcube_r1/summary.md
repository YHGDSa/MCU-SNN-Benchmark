# Capture: stm32_rq5_xcube

Status: **PASS_WITH_NOTES**

## Identity / firmware / boot

- MAC / UID: `<board-uid>`
- Identity status: `True`
- Firmware bin SHA-256: `5005e2762d5fe232580d04e15901144598dd5b0337840d35f26a02949718d6d5`
- Manifest SHA match: `True`
- Flash readback/verify: `PASS`
- Reset method: `openocd`
- Boot method: `reset_run_boot_print`

## Validation

| check | result |
|---|---|
| `stm32_row_count` | PASS |
| `stm32_structure` | PASS |
| `stm32_cycles_positive` | PASS |
| `stm32_run_ok` | PASS |
| `stm32_hash_stable` | PASS |
| `firmware_sha_matches_manifest` | PASS |
| `identity_recorded` | PASS |
| `flash_verified` | PASS |

## Notes

- STM32 RQ5 is a runtime/library timing comparison only; not numerical equivalence between model exports.
- STM32 RQ5 output hash is stable within each sample, but is not compared to the portable export.

## Timing: all

| series | rows | median cycles | round range % | bootstrap median CI95 |
|---|---:|---:|---:|---|
| `by_engine.xcube_ai` | 120 | 139178.0 | 0.0000 | [139178.0, 139178.0] |

## Timing hygiene

`STABLE`

