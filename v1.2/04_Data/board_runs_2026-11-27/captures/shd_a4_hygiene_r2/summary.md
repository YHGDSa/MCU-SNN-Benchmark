# Capture: shd_a4_hygiene

Status: **PASS**

## Identity / firmware / boot

- MAC / UID: `<board-mac>`
- Identity status: `PASS`
- Firmware bin SHA-256: `5380dcd2a89e456655c727c01a29fe09a421b57e40480b31a38f92c552a1cffd`
- Manifest SHA match: `True`
- Flash readback/verify: `PASS`
- Reset method: `dtr_rts_pulse`
- Boot method: `app_boot_after_reset`

## Validation

| check | result |
|---|---|
| `a4_row_count` | PASS |
| `a4_structure` | PASS |
| `a4_status_pass` | PASS |
| `a4_hashes` | PASS |
| `a4_hash_stable` | PASS |
| `a4_bc_equal` | PASS |
| `firmware_sha_matches_manifest` | PASS |
| `identity_recorded` | PASS |
| `flash_verified` | PASS |

## Timing: all

| series | rows | median cycles | round range % | bootstrap median CI95 |
|---|---:|---:|---:|---|
| `by_engine.A` | 480 | 1019205.0 | 0.0169 | [1018908.0, 1019871.0] |
| `by_engine.B` | 480 | 8840590.5 | 4.5812 | [6152845.0, 11672333.0] |
| `by_engine.C` | 480 | 4474414.0 | 1.3743 | [4387213.0, 4611664.0] |

| ratio | pairs | median | CI95 (median ratio) | CI95 (ratio of medians) | round range % |
|---|---:|---:|---|---|---:|
| `ratios_by_T.4.C_over_B` | 20 | 0.760139 | [0.666695, 0.809810] | [0.661743, 0.811366] | 1.4101 |
| `ratios_by_T.4.A_over_B` | 20 | 0.335580 | [0.333574, 0.338243] | [0.333711, 0.337319] | 3.3387 |
| `ratios_by_T.4.A_over_C` | 20 | 0.441971 | [0.413438, 0.505579] | [0.412937, 0.507410] | 1.5500 |
| `ratios_by_T.8.C_over_B` | 20 | 0.689394 | [0.642120, 0.733603] | [0.639678, 0.734782] | 1.0177 |
| `ratios_by_T.8.A_over_B` | 20 | 0.168775 | [0.167445, 0.170003] | [0.167490, 0.169824] | 3.5912 |
| `ratios_by_T.8.A_over_C` | 20 | 0.242485 | [0.228051, 0.263686] | [0.228989, 0.263553] | 2.3521 |
| `ratios_by_T.16.C_over_B` | 20 | 0.446144 | [0.399400, 0.515054] | [0.399701, 0.516541] | 2.1781 |
| `ratios_by_T.16.A_over_B` | 20 | 0.084644 | [0.084352, 0.085203] | [0.084110, 0.085305] | 4.0673 |
| `ratios_by_T.16.A_over_C` | 20 | 0.190174 | [0.163788, 0.213050] | [0.163843, 0.211959] | 2.3726 |
| `ratios_by_T.25.C_over_B` | 20 | 0.284669 | [0.256055, 0.331556] | [0.255851, 0.331832] | 1.3848 |
| `ratios_by_T.25.A_over_B` | 20 | 0.053947 | [0.053831, 0.054156] | [0.053660, 0.054192] | 3.0494 |
| `ratios_by_T.25.A_over_C` | 20 | 0.189261 | [0.162221, 0.212024] | [0.162577, 0.211372] | 1.4267 |

### Predecessor strata: `by_engine.A`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `first` | 480 | 1019205.0 | 0.0000 |

### Predecessor strata: `by_engine.B`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `A` | 240 | 9216734.5 | 4.2547 |
| `C` | 240 | 8812994.0 | -0.3122 |

### Predecessor strata: `by_engine.C`

| predecessor | rows | median cycles | delta vs series median % |
|---|---:|---:|---:|
| `B` | 240 | 4503722.5 | 0.6550 |
| `A` | 240 | 4442666.5 | -0.7095 |

## Timing hygiene

`CONDITIONAL`

- round range >1%: `by_engine.B`
- round range >1%: `by_engine.C`
- round range >1%: `ratios_by_T.4.C_over_B`
- round range >1%: `ratios_by_T.4.A_over_B`
- round range >1%: `ratios_by_T.4.A_over_C`
- round range >1%: `ratios_by_T.8.C_over_B`
- round range >1%: `ratios_by_T.8.A_over_B`
- round range >1%: `ratios_by_T.8.A_over_C`
- round range >1%: `ratios_by_T.16.C_over_B`
- round range >1%: `ratios_by_T.16.A_over_B`
- round range >1%: `ratios_by_T.16.A_over_C`
- round range >1%: `ratios_by_T.25.C_over_B`
- round range >1%: `ratios_by_T.25.A_over_B`
- round range >1%: `ratios_by_T.25.A_over_C`
