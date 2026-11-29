# Capture: shd_rq5_flash

Status: **PASS**

## Identity / firmware / boot

- MAC / UID: `<board-mac>`
- Identity status: `PASS`
- Firmware bin SHA-256: `e58bd2af4d64d7cbd7a7f9cef8aa6fb403b476784cae7c09d2d97e8b9905eb9a`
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
| `by_kernel.K1_C_zero` | 6 | 122198.0 | 0.2038 | [122197.0, 122322.0] |
| `by_kernel.K2_C_cells` | 180 | 18846427.0 | 3.1525 | [17417782.0, 19147150.0] |
| `by_kernel.K3_C_real` | 18 | 5009476.0 | 0.0682 | [4972594.0, 6750706.0] |
| `by_kernel.K4_B_dense` | 180 | 19130699.0 | 0.1624 | [19130000.0, 19147334.0] |
| `by_kernel.K5_A_ann` | 18 | 1019957.5 | 0.0571 | [1019479.0, 1019983.0] |

### Predecessor strata: `by_kernel.K0_empty`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `first` | 6 | 15.0 | 0.0000 |

### Predecessor strata: `by_kernel.K1_C_zero`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K0_empty` | 6 | 122198.0 | 0.0000 |

### Predecessor strata: `by_kernel.K2_C_cells`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K1_C_zero` | 6 | 17580232.0 | -6.7185 |
| `K2_C_cells` | 174 | 18846427.0 | 0.0000 |

### Predecessor strata: `by_kernel.K3_C_real`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K2_C_cells` | 6 | 6793994.5 | 35.6229 |
| `K3_C_real` | 12 | 4989854.5 | -0.3917 |

### Predecessor strata: `by_kernel.K4_B_dense`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K3_C_real` | 6 | 18695436.5 | -2.2752 |
| `K4_B_dense` | 174 | 19130927.0 | 0.0012 |

### Predecessor strata: `by_kernel.K5_A_ann`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `K4_B_dense` | 6 | 1019012.5 | -0.0927 |
| `K5_A_ann` | 12 | 1019983.0 | 0.0025 |

## Timing hygiene

`CONDITIONAL`

- round range >1%: `by_kernel.K0_empty`
- round range >1%: `by_kernel.K2_C_cells`
