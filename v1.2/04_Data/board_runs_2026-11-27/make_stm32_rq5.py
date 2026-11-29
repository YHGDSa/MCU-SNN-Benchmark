#!/usr/bin/env python3
"""Build STM32 SHD RQ5 timing images: portable INT8 C ANN vs X-CUBE-AI."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

RUN = Path(__file__).resolve()
ROOT = RUN.parents[4]
BASE = ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26"
sys.path.insert(0, str(BASE))
import make_stm32_a3 as base  # noqa: E402

AI = ROOT / "handoff/artifacts/shd_int8/ann/xcube_ai"
AI_LIB = Path("<local-path>")
PORT = ROOT / "acceptance/tier2/a5_a6_prep/board_runs_2026-11-26/build/shd_ann"
GOLD = ROOT / "handoff/artifacts/stm32_shd_benchmark"
OUT = RUN.parent / "build"

COMMON = None


def common_prefix():
    text = (BASE / "make_stm32_a3.py").read_text(encoding="utf-8")
    body = text.split("MAIN = r'''", 1)[1].split("'''", 1)[0]
    return body[body.index("static uint32_t clock_start"):body.index("static uint32_t output_hash")]


MAIN_PORT = r'''#include <stdint.h>
#include <string.h>
#include "stm32f4xx.h"
#include "ann_model.h"
#include "ann_vectors.h"

__COMMON__

static int8_t out[20];

int main(void)
{
    const uint32_t hz = clock_start();
    uart_start(hz);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    write_text("RQ5_START platform=stm32 engine=portable samples=20 rounds=6\r\n");
    const int8_t *input = ann_vector_inputs;
    for (unsigned round = 0; round < 6; ++round) {
        for (unsigned i = 0; i < 20; ++i) {
            ann_infer(input + i * 700, out);
            __disable_irq();
            DWT->CYCCNT = 0;
            ann_infer(input + i * 700, out);
            uint32_t c = DWT->CYCCNT;
            __enable_irq();
            write_text("RQ5_ROW platform=stm32 engine=portable sample=");
            write_uint(i);
            write_text(" round=");
            write_uint(round);
            write_text(" cycles=");
            write_uint(c);
            write_text("\r\n");
        }
    }
    write_text("RQ5_SUMMARY platform=stm32 engine=portable status=PASS\r\n");
    while (1) {}
}
'''

MAIN_AI = r'''#include <stdint.h>
#include <string.h>
#include "stm32f4xx.h"
#include "ann_mnist.h"
#include "ann_mnist_data.h"
#include "ann_golden.h"
#include "ann_vectors.h"

__COMMON__

static _Alignas(32) uint8_t activations[AI_ANN_MNIST_DATA_ACTIVATIONS_SIZE];
static ai_handle network;
static ai_buffer *input;
static ai_buffer *output;

static uint32_t hash_bytes(const uint8_t *data, unsigned count)
{
    uint32_t h = 2166136261u;
    for (unsigned i = 0; i < count; ++i) h = (h ^ data[i]) * 16777619u;
    return h;
}

int main(void)
{
    const uint32_t hz = clock_start();
    uart_start(hz);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    write_text("RQ5_BOOT platform=stm32 engine=xcube_ai\r\n");
    RCC->AHB1ENR |= RCC_AHB1ENR_CRCEN;
    const ai_handle handles[] = {AI_HANDLE_PTR(activations)};
    ai_error error = ai_ann_mnist_create_and_init(&network, handles, NULL);
    if (error.type != AI_ERROR_NONE) {
        write_text("RQ5_INIT_FAIL type="); write_uint(error.type);
        write_text(" code="); write_uint(error.code); write_text("\r\n");
        while (1) {}
    }
    input = ai_ann_mnist_inputs_get(network, NULL);
    output = ai_ann_mnist_outputs_get(network, NULL);
    if (!input || !input->data || !output || !output->data) {
        write_text("RQ5_IO_FAIL\r\n");
        while (1) {}
    }
    write_text("RQ5_START platform=stm32 engine=xcube_ai samples=20 rounds=6\r\n");
    for (unsigned round = 0; round < 6; ++round) {
        for (unsigned i = 0; i < 20; ++i) {
            memcpy(input->data, ann_vector_inputs + i * 700, 700);
            ai_ann_mnist_run(network, input, output);
            __disable_irq();
            DWT->CYCCNT = 0;
            ai_bool ok = ai_ann_mnist_run(network, input, output);
            uint32_t c = DWT->CYCCNT;
            __enable_irq();
            write_text("RQ5_ROW platform=stm32 engine=xcube_ai sample=");
            write_uint(i);
            write_text(" round=");
            write_uint(round);
            write_text(" cycles=");
            write_uint(c);
            write_text(" ok="); write_uint(ok ? 1 : 0);
            write_text(" hash="); write_uint(hash_bytes((const uint8_t*)output->data, 20));
            write_text("\r\n");
        }
    }
    write_text("RQ5_SUMMARY platform=stm32 engine=xcube_ai status=PASS\r\n");
    while (1) {}
}
'''


def build(engine):
    common = common_prefix()
    dst = OUT / f"stm32_rq5_{engine}"
    dst.mkdir(parents=True, exist_ok=True)
    main = (MAIN_PORT if engine == "portable" else MAIN_AI).replace("__COMMON__", common)
    (dst / "main.c").write_text(main, encoding="utf-8")
    cpu = ["-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard"]
    if engine == "portable":
        sources = [dst / "main.c", PORT / "src/ann_model.c", PORT / "src/ann_infer.c", PORT / "src/ann_vectors.c"]
        sources += [base.LAB / "Core/Src/system_stm32f4xx.c", base.LAB / "startup_stm32f407xx.s"]
        incs = [dst, PORT / "include"]
        libs = []
    else:
        sources = [dst / "main.c"] + sorted(AI.glob("*.c")) + [PORT / "src/ann_vectors.c"]
        sources += [base.LAB / "Core/Src/system_stm32f4xx.c", base.LAB / "startup_stm32f407xx.s"]
        incs = [dst, AI, GOLD, PORT / "include", Path("<local-path>")]
        libs = [AI_LIB]
    incs += [base.LAB / "Drivers/CMSIS/Include", base.LAB / "Drivers/CMSIS/Device/ST/STM32F4xx/Include"]
    flags = [*cpu, "-O2", "-ffunction-sections", "-fdata-sections", "-DSTM32F407xx", "-DHSE_VALUE=8000000"]
    for inc in incs:
        flags += ["-I", str(inc)]
    objects = []
    for src in sources:
        obj = dst / (src.stem + ".o")
        subprocess.run([str(base.ARM_GCC), *flags, "-c", str(src), "-o", str(obj)], check=True)
        objects.append(obj)
    elf = dst / f"stm32_rq5_{engine}.elf"
    binary = dst / f"stm32_rq5_{engine}.bin"
    cmd = [str(base.ARM_GCC), *cpu, "--specs=nano.specs", "--specs=nosys.specs",
           "-T", str(base.LAB / "STM32F407ZGTX_FLASH.ld"), *[str(o) for o in objects], *[str(x) for x in libs],
           "-lm", "-Wl,--gc-sections,--print-memory-usage", "-o", str(elf)]
    subprocess.run(cmd, check=True)
    subprocess.run([str(base.ARM_GCC.with_name("arm-none-eabi-objcopy.exe")), "-O", "binary", str(elf), str(binary)], check=True)
    data = binary.read_bytes()
    report = {
        "engine": engine,
        "dataset": "shd",
        "elf": str(elf.relative_to(ROOT)),
        "bin": str(binary.relative_to(ROOT)),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
        "sources": [str(p.relative_to(ROOT)) for p in sources],
        "ai_runtime": None if engine == "portable" else str(AI_LIB),
    }
    (dst / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["portable", "xcube"], required=True)
    build(ap.parse_args().engine)