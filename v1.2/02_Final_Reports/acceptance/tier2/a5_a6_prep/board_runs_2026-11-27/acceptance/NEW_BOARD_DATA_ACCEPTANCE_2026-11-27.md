# New board data acceptance (2026-11-27)

Status: **ACCEPTED_WITH_CONDITIONAL_TIMING**

Capture manifest: `PASS` (120 files)

## Final captures

| gate | capture | status | timing | rows |
|---|---|---|---|---:|
| A2 | `captures/shd_a2_hygiene` | PASS | CONDITIONAL | 720 |
| A4 | `captures/shd_a4_hygiene_r2` | PASS | CONDITIONAL | 1440 |
| RQ5_FLASH | `captures/shd_rq5_flash` | PASS | CONDITIONAL | 408 |
| RQ5_DRAM | `captures/shd_rq5_dram` | PASS | CONDITIONAL | 408 |
| STM32_PORTABLE | `captures/stm32_rq5_portable_r1` | PASS_WITH_NOTES | STABLE | 120 |
| STM32_XCUBE | `captures/stm32_rq5_xcube_r1` | PASS_WITH_NOTES | STABLE | 120 |

## Recomputed timing

| item | ratio | bootstrap 95% CI | round range % |
|---|---:|---|---:|
| A2 interleaved C/B | 0.285651 | [0.255596, 0.329357] | 2.8082 |
| A2 interleaved A/B | 0.053814 | [0.053577, 0.053972] | - |
| A2 interleaved A/C | 0.188910 | [0.163348, 0.210686] | - |

### A4 C/B by T

| T | C/B | 95% CI | A/B | 95% CI |
|---:|---:|---|---:|---|
| 4 | 0.760139 | [0.666695, 0.809810] | 0.335580 | [0.333574, 0.338243] |
| 8 | 0.689394 | [0.642120, 0.733603] | 0.168775 | [0.167445, 0.170003] |
| 16 | 0.446144 | [0.399400, 0.515054] | 0.084644 | [0.084352, 0.085203] |
| 25 | 0.284669 | [0.256055, 0.331556] | 0.053947 | [0.053831, 0.054156] |

### RQ5 flash/DRAM by kernel

| kernel | flash/DRAM | 95% CI | round range % |
|---|---:|---|---:|
| K0_empty | 1.000000 | [1.000000, 1.000000] | 0.0000 |
| K1_C_zero | 0.999980 | [0.999980, 0.999980] | 0.0196 |
| K2_C_cells | 1.687848 | [1.664877, 1.701701] | 3.1531 |
| K3_C_real | 3.037329 | [2.912754, 3.364331] | 0.0682 |
| K4_B_dense | 1.666661 | [1.665614, 1.666704] | 0.1624 |
| K5_A_ann | 1.000327 | [1.000274, 1.000353] | 0.0887 |

### STM32 runtime

| portable/xcube | 95% CI | portable median | xcube median | scope |
|---:|---|---:|---:|---|
| 3.280849 | [3.280734, 3.283263] | 456622 | 139178 | runtime/library only; no numerical equivalence |

## Gates

- **A2**: `{"output_equality": "PASS", "timing": "CONDITIONAL", "max_round_range_pct": 2.808210407336076, "same_firmware_A_B_C": true, "C_over_B_median": 0.2856506149022877}`
- **A4**: `{"output_equality": "PASS", "timing": "CONDITIONAL", "max_round_range_pct": 4.581195675385685, "same_firmware_A_B_C": true, "A_engine_present": true}`
- **RQ5_ESP32**: `{"integrity": "PASS", "K2_flash_over_dram": 1.687848310063804, "K4_flash_over_dram": 1.6666605147927824, "K2_round_range_pct": 3.15253971488596, "K4_round_range_pct": 0.16239261060040366, "status": "ANSWERED_DESCRIPTIVE", "hygiene": "CONDITIONAL"}`
- **RQ5_STM32**: `{"integrity": "PASS_WITH_NOTES", "portable_median_cycles": 456622.0, "xcube_median_cycles": 139178.0, "portable_over_xcube": 3.2808489847533373, "scope": "RUNTIME_LIBRARY_ONLY", "numerical_equivalence": "NOT_CLAIMED", "note": "same 20 SHD inputs; model exports differ; output hashes are stable within sample but are not compared as equivalence"}`

## Rejected / diagnostic captures

| capture | status | rows | reason |
|---|---|---:|---|
| `captures/shd_a4_hygiene` | FAIL | 960 | rejected: parser missed A-row input_hash before capture-script fix; 960 rows |
| `captures/shd_a4_hygiene_r1` | FAIL | 1440 | rejected: firmware emitted B/C rows in fixed B,C order while order label alternated |
| `captures/stm32_rq5_portable` | FAIL | 0 | rejected: OpenOCD script path not supplied; no target reset/capture |
| `captures/stm32_rq5_xcube` | FAIL | 0 | rejected: X-CUBE-AI init failed with AI_ERROR_CREATE_FAILED/LOCK (CRC clock not enabled) |
| `captures/stm32_rq5_xcube_diag` | FAIL | 0 | diagnostic only: timeout 10 s, boot/init failure observed |
| `captures/stm32_rq5_xcube_diag_r2` | PASS_WITH_NOTES | 120 | diagnostic only: CRC fixed, but timeout 10 s and serial start truncated |
| `captures/stm32_rq5_xcube_diag_r3` | PASS_WITH_NOTES | 120 | diagnostic only: timeout 10 s; final image later captured cleanly |

## Notes

- A2 SHD timing remains CONDITIONAL: interleaved B/C round ranges exceed 1%.
- A4 SHD timing remains CONDITIONAL across engine medians; A/B/C are now same-firmware with actual execution order emitted.
- RQ5 ESP32 K2 (cell-driven sparse) remains CONDITIONAL in round range; K4 dense is stable.
- RQ5 STM32 is accepted only as a runtime/library timing comparison; no numerical-equivalence claim.
- Rejected diagnostic/failed captures remain in the capture tree and are not used as evidence.
- This acceptance does not change A5 PENDING_CALIBRATION or any 2026-11-26 baseline conclusion.

