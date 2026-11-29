# Capture: shd_rq5_dram

Status: **PASS**

## Identity / firmware / boot

- MAC / UID: `<board-mac>`
- Identity status: `PASS`
- Firmware bin SHA-256: `0defaa4a32c38c180a440553a360c1e775606cdcb18a4c59eb683636ea1e423f`
- Manifest SHA match: `True`
- Flash readback/verify: `PASS`
- Reset method: `dtr_rts_pulse`
- Boot method: `app_boot_after_reset`

## Validation

| check | result |
|---|---|
| `a5_row_count` | PASS |
| `a5_structure` | PASS |
| `a5_kernel_counts` | PASS |
| `a5_cycles_positive` | PASS |
| `a5_k0_hash_zero` | PASS |
| `a5_k3_hashes` | PASS |
| `a5_k5_hashes` | PASS |
| `a5_k2_equals_k4` | PASS |
| `a5_hash_stable` | PASS |
| `a5_k1_nonzero_zero` | PASS |
| `a5_k2_cells_positive` | PASS |
| `firmware_sha_matches_manifest` | PASS |
| `identity_recorded` | PASS |
| `flash_verified` | PASS |

## Timing: all

| series | rows | median cycles | round range % | bootstrap median CI95 |
|---|---:|---:|---:|---|
| `by_kernel.K0_empty` | 6 | 15.0 | 1073.3333 | [15.0, 95.5] |
| `by_kernel.K1_C_zero` | 6 | 122200.5 | 0.2152 | [122196.5, 122338.5] |
| `by_kernel.K2_C_cells` | 180 | 10705041.0 | 0.0005 | [10418876.5, 10991013.5] |
| `by_kernel.K3_C_real` | 18 | 1719841.5 | 0.0009 | [1633774.0, 2019410.5] |
| `by_kernel.K4_B_dense` | 180 | 11487012.5 | 0.0009 | [11486954.5, 11487034.5] |
| `by_kernel.K5_A_ann` | 18 | 1019564.0 | 0.0327 | [1018898.5, 1019672.5] |

### Predecessor strata: `by_kernel.K0_empty`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `first` | 6 | 15.0 | 0.0000 |

### Predecessor strata: `by_kernel.K1_C_zero`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K0_empty` | 6 | 122200.5 | 0.0000 |

### Predecessor strata: `by_kernel.K2_C_cells`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K1_C_zero` | 6 | 6416929.0 | -40.0569 |
| `K2_C_cells` | 174 | 10705041.0 | 0.0000 |

### Predecessor strata: `by_kernel.K3_C_real`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K2_C_cells` | 6 | 2019419.0 | 17.4189 |
| `K3_C_real` | 12 | 1676804.5 | -2.5024 |

### Predecessor strata: `by_kernel.K4_B_dense`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K3_C_real` | 6 | 11487072.0 | 0.0005 |
| `K4_B_dense` | 174 | 11487004.0 | -0.0001 |

### Predecessor strata: `by_kernel.K5_A_ann`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K4_B_dense` | 6 | 1018733.5 | -0.0815 |
| `K5_A_ann` | 12 | 1019668.0 | 0.0102 |

## Timing hygiene

`CONDITIONAL`

- round range >1%: `by_kernel.K0_empty`
