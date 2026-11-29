# Final public snapshot · v1.2

This snapshot is derived from the 2026-11-27 board campaign and the 2026-11-28 handover corrections. The original private bundle passed all ten offline verification checks. The public replay uses the selected published CSVs.

| Directory | Contents |
| --- | --- |
| [05_Firmware/source](05_Firmware/source/) | Four ESP32-S3 PlatformIO firmware projects for SHD hygiene and RQ5, plus the application entry points for the STM32 portable and X-CUBE-AI timing images. |
| [04_Data](04_Data/) | Final and baseline result CSVs, analysis tools, and board acceptance. |
| [02_Final_Reports](02_Final_Reports/) | A2–A6, resource, and timing analysis reports. |
| [01_Baseline](01_Baseline/) | Frozen Tier 2 protocol. |
| [esp32](esp32/) and [esp32_events](esp32_events/) | Earlier board projects and generation scripts. |
| [handoff/artifacts](handoff/artifacts/) | Reference, generation, and analysis code from the handover. |

## Build and replay

With PlatformIO installed, build an ESP32-S3 firmware project from the repository root:

```bash
python -m platformio run -d v1.2/05_Firmware/source/shd_a2_hygiene
python v1.2/04_Data/board_runs_2026-11-27/replay_public.py
```

The same PlatformIO build command applies to `shd_a4_hygiene`, `shd_rq5_flash`, and `shd_rq5_dram`. STM32 build scripts require the local STM32 toolchain and vendor dependencies, including the applicable X-CUBE-AI components. Board build and flashing were outside the scope of the public replay.

Device identifiers, personal paths, private sign-off records, flash readbacks, generated firmware binaries, third-party runtime packages, and redundant handover copies are outside this public snapshot. Some original scripts refer to those private inputs. The original manifest is tied to the handover bundle. The [public replay](04_Data/board_runs_2026-11-27/replay_public.py) can run from a clean checkout.

## Dataset attribution

- [Spiking Heidelberg Digits](https://zenkelab.org/resources/spiking-heidelberg-datasets-shd/) by Benjamin Cramer, Yannik Stradmann, Johannes Schemmel, and Friedemann Zenke is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Included SHD test fixtures contain selected and transformed inputs.
- [Neuromorphic MNIST](https://www.garrickorchard.com/datasets/n-mnist) by Garrick Orchard, Ajinkya Jayawant, Gregory K. Cohen, and Nitish Thakor is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Included N-MNIST test fixtures contain selected and transformed inputs and retain that license.
- [MNIST](https://yann.lecun.com/exdb/mnist/) is the source of the handwritten-digit baseline fixtures.
