# Capture: stm32_rq5_portable

Status: **PASS_WITH_NOTES**

## Identity / firmware / boot

- MAC / UID: `<board-uid>`
- Identity status: `True`
- Firmware bin SHA-256: `7282665fa5474be19861c4692202a40221c599be5c65eaf355460c54d8c52b45`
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
| `firmware_sha_matches_manifest` | PASS |
| `identity_recorded` | PASS |
| `flash_verified` | PASS |

## Notes

- STM32 RQ5 firmware does not emit an output hash; row/round/cycle checks only.

## Timing: all

| series | rows | median cycles | round range % | bootstrap median CI95 |
|---|---:|---:|---:|---|
| `by_engine.portable` | 120 | 456622.0 | 0.0000 | [456622.0, 456910.0] |

## Timing hygiene

`STABLE`

