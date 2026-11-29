# Capture: shd_a2_hygiene

Status: **PASS**

## Identity / firmware / boot

- MAC / UID: `<board-mac>`
- Identity status: `PASS`
- Firmware bin SHA-256: `d67f4866aada99b3bc21120434242aba4185003ca15d0ca173fdecdb523f4502`
- Manifest SHA match: `True`
- Flash readback/verify: `PASS`
- Reset method: `dtr_rts_pulse`
- Boot method: `app_boot_after_reset`

## Validation

| check | result |
|---|---|
| `independent_independent_engine_count` | PASS |
| `independent_independent_row_count` | PASS |
| `independent_independent_structure` | PASS |
| `independent_independent_status_pass` | PASS |
| `independent_independent_hashes` | PASS |
| `interleaved_interleaved_row_count` | PASS |
| `interleaved_interleaved_structure` | PASS |
| `interleaved_interleaved_status_pass` | PASS |
| `interleaved_interleaved_hashes` | PASS |
| `firmware_sha_matches_manifest` | PASS |
| `identity_recorded` | PASS |
| `flash_verified` | PASS |

## Timing: all

| series | rows | median cycles | round range % | bootstrap median CI95 |
|---|---:|---:|---:|---|
| `independent.A` | 120 | 1020082.5 | 0.0594 | [1019328.0, 1020774.0] |
| `independent.B` | 120 | 19176031.0 | 0.0006 | [19175866.0, 19176118.0] |
| `independent.C` | 120 | 5282294.0 | 0.4379 | [4957094.0, 5814653.0] |
| `interleaved.A` | 120 | 1020156.0 | 0.0451 | [1019310.0, 1020564.0] |
| `interleaved.B` | 120 | 19103645.5 | 2.8082 | [18813903.5, 19175074.0] |
| `interleaved.C` | 120 | 5383133.0 | 1.6795 | [5062580.0, 6027362.0] |

| ratio | pairs | median | CI95 (median ratio) | CI95 (ratio of medians) | round range % |
|---|---:|---:|---|---|---:|
| `independent_ratios.C_over_B` | 20 | 0.274909 | [0.244736, 0.319863] | [0.244735, 0.319858] | 0.4418 |
| `independent_ratios.A_over_B` | 20 | 0.053185 | [0.053055, 0.053286] | [0.053055, 0.053287] | 0.0565 |
| `independent_ratios.A_over_C` | 20 | 0.193687 | [0.166957, 0.217790] | [0.166320, 0.217313] | 0.4846 |
| `interleaved_ratios.C_over_B` | 20 | 0.285651 | [0.255596, 0.329357] | [0.255621, 0.329757] | 2.3224 |
| `interleaved_ratios.A_over_B` | 20 | 0.053814 | [0.053577, 0.053972] | [0.053589, 0.053910] | 2.7470 |
| `interleaved_ratios.A_over_C` | 20 | 0.188910 | [0.163348, 0.210686] | [0.162996, 0.210475] | 1.6412 |

### Predecessor strata: `independent.A`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `cold_boot` | 120 | 1020082.5 | 0.0000 |

### Predecessor strata: `independent.B`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `cold_boot` | 120 | 19176031.0 | 0.0000 |

### Predecessor strata: `independent.C`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `cold_boot` | 120 | 5282294.0 | 0.0000 |

### Predecessor strata: `interleaved.A`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `first` | 40 | 1020342.0 | 0.0182 |
| `B` | 40 | 1019977.5 | -0.0175 |
| `C` | 40 | 1020241.5 | 0.0084 |

### Predecessor strata: `interleaved.B`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `A` | 40 | 19176031.0 | 0.3789 |
| `C` | 40 | 18664000.0 | -2.3014 |
| `first` | 40 | 19103645.5 | 0.0000 |

### Predecessor strata: `interleaved.C`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `B` | 40 | 5445474.5 | 1.1581 |
| `first` | 40 | 5383746.5 | 0.0114 |
| `A` | 40 | 5356319.0 | -0.4981 |

## Timing hygiene

`CONDITIONAL`

- round range >1%: `interleaved.B`
- round range >1%: `interleaved.C`
- round range >1%: `interleaved_ratios.C_over_B`
- round range >1%: `interleaved_ratios.A_over_B`
- round range >1%: `interleaved_ratios.A_over_C`
