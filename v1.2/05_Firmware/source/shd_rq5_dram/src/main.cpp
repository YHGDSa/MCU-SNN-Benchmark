#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "mnist_snn_int8_weights.h"
#include "snn_golden.h"
#include "ann_model.h"
#include "ann_real_vectors.h"
#include "a5_rasters.h"

extern "C" {
void mnist_snn_int8_infer(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void ann_infer(const int8_t *, int8_t *);
uint32_t ann_fnv1a(const int8_t *, uint32_t);
}

#define A5_DATASET "shd"
#define A5_ROUNDS 6
#define A5_FRAME ((SNN_INPUTS + 7) / 8)

static int32_t logits[SNN_OUTPUTS];
static uint8_t spikes[SNN_STEPS * SNN_HIDDEN];
static int32_t membrane[SNN_HIDDEN];
static int8_t ann_out[ANN_OUTPUT_SIZE];
static const uint8_t zero_raster[SNN_STEPS * A5_FRAME] = {0};
static volatile uint32_t k0_sink;
static void __attribute__((noinline)) k0_empty(void) { k0_sink++; }

static uint32_t cycles()
{
    uint32_t value;
    asm volatile("rsr.ccount %0" : "=a"(value) : : "memory");
    return value;
}

static uint32_t hash_byte(uint32_t digest, uint8_t byte)
{
    return (digest ^ byte) * UINT32_C(16777619);
}

static uint32_t hash_words(uint32_t digest, const int32_t *words, size_t count)
{
    for (size_t i = 0; i < count; ++i) {
        uint32_t word = static_cast<uint32_t>(words[i]);
        for (unsigned shift = 0; shift < 32; shift += 8) {
            digest = hash_byte(digest, static_cast<uint8_t>(word >> shift));
        }
    }
    return digest;
}

static uint32_t digest_snn()
{
    uint32_t digest = hash_words(UINT32_C(2166136261), logits, SNN_OUTPUTS);
    for (uint8_t byte : spikes) digest = hash_byte(digest, byte);
    return hash_words(digest, membrane, SNN_HIDDEN);
}

static uint32_t count_cells(const uint8_t *raster)
{
    uint32_t total = 0;
    for (size_t step = 0; step < SNN_STEPS; ++step) {
        const uint8_t *frame = raster + step * A5_FRAME;
        for (size_t byte = 0; byte < A5_FRAME; ++byte) {
            unsigned int bits = frame[byte];
            if (SNN_INPUTS % 8 && byte == A5_FRAME - 1)
                bits &= (1u << (SNN_INPUTS % 8)) - 1u;
            total += (uint32_t)__builtin_popcount(bits);
        }
    }
    return total;
}

static uint32_t count_nonzero_bytes(const uint8_t *raster)
{
    uint32_t total = 0;
    for (size_t step = 0; step < SNN_STEPS; ++step) {
        const uint8_t *frame = raster + step * A5_FRAME;
        for (size_t byte = 0; byte < A5_FRAME; ++byte) {
            unsigned int bits = frame[byte];
            if (SNN_INPUTS % 8 && byte == A5_FRAME - 1)
                bits &= (1u << (SNN_INPUTS % 8)) - 1u;
            total += bits ? 1 : 0;
        }
    }
    return total;
}

static uint32_t count_hidden()
{
    uint32_t total = 0;
    for (size_t i = 0; i < SNN_STEPS * SNN_HIDDEN; ++i) total += spikes[i] ? 1 : 0;
    return total;
}

static bool run_case(const char *kernel, uint8_t kind, const uint8_t *raster,
                     uint8_t sample, uint8_t round, const char *order,
                     int level, int layout)
{
    uint32_t hash = 0;
    uint32_t cells = 0;
    uint32_t nonzero = 0;
    uint32_t hidden = 0;
    uint32_t start;
    uint32_t elapsed;
    bool passed = true;

    if (kind == 0) {
        k0_empty();
        noInterrupts();
        start = cycles();
        k0_empty();
        elapsed = cycles() - start;
        interrupts();
    } else if (kind == 5) {
        ann_infer(ann_real_inputs[sample], ann_out);
        noInterrupts();
        start = cycles();
        ann_infer(ann_real_inputs[sample], ann_out);
        elapsed = cycles() - start;
        interrupts();
        hash = ann_fnv1a(ann_out, ANN_OUTPUT_SIZE);
        passed = hash == ann_real_hashes[sample];
    } else {
        cells = count_cells(raster) / SNN_STEPS;
        nonzero = count_nonzero_bytes(raster);
        if (kind == 4) {
            mnist_snn_int8_infer(raster, logits, spikes, membrane);
        } else {
            mnist_snn_int8_sparse(raster, logits, spikes, membrane);
        }
        noInterrupts();
        const uint32_t t0 = cycles();
        if (kind == 4) {
            mnist_snn_int8_infer(raster, logits, spikes, membrane);
        } else {
            mnist_snn_int8_sparse(raster, logits, spikes, membrane);
        }
        elapsed = cycles() - t0;
        interrupts();
        hidden = count_hidden();
        hash = digest_snn();
        if (kind == 3) passed = hash == golden_hashes[sample];
    }
    Serial.printf("A5_ROW dataset=%s kernel=%s round=%u order=%s level=%d layout=%d sample=%u cells=%lu nonzero=%lu hidden=%lu cycles=%lu hash=%lu\r\n",
                  A5_DATASET, kernel, (unsigned)round, order, level, layout,
                  (unsigned)sample, (unsigned long)cells, (unsigned long)nonzero,
                  (unsigned long)hidden, (unsigned long)elapsed, (unsigned long)hash);
    return passed && elapsed > 0;
}

static void run_suite()
{
    bool passed = true;
    unsigned rows = 0;
    Serial.printf("A5_START dataset=%s clock_hz=%lu levels=%d layouts=%d rounds=%d\r\n",
                  A5_DATASET, (unsigned long)(getCpuFrequencyMhz() * 1000000UL),
                  A5_LEVEL_COUNT, A5_LAYOUTS, A5_ROUNDS);

    /* Warm-up outside the measured rows. */
    mnist_snn_int8_infer(a5_rasters[0][0], logits, spikes, membrane);
    mnist_snn_int8_sparse(a5_rasters[0][0], logits, spikes, membrane);
    ann_infer(ann_real_inputs[0], ann_out);
    delay(5);

    for (uint8_t round = 0; round < A5_ROUNDS; ++round) {
        const bool rev = (round & 1u) != 0;
        const char *order = rev ? "reverse" : "forward";
        passed &= run_case("K0_empty", 0, zero_raster, 0, round, order, -1, -1); ++rows;
        passed &= run_case("K1_C_zero", 1, zero_raster, 0, round, order, -1, -1); ++rows;
        for (int i = 0; i < A5_LEVEL_COUNT; ++i) {
            int level = rev ? A5_LEVEL_COUNT - 1 - i : i;
            for (int j = 0; j < A5_LAYOUTS; ++j) {
                int layout = rev ? A5_LAYOUTS - 1 - j : j;
                passed &= run_case("K2_C_cells", 2, a5_rasters[level][layout], 0, round, order, level, layout);
                ++rows;
            }
        }
        for (uint8_t s = 0; s < A5_REAL_SAMPLES; ++s) {
            passed &= run_case("K3_C_real", 3, golden_rasters[s], s, round, order, -1, -1); ++rows;
        }
        for (int i = 0; i < A5_LEVEL_COUNT; ++i) {
            int level = rev ? A5_LEVEL_COUNT - 1 - i : i;
            for (int j = 0; j < A5_LAYOUTS; ++j) {
                int layout = rev ? A5_LAYOUTS - 1 - j : j;
                passed &= run_case("K4_B_dense", 4, a5_rasters[level][layout], 0, round, order, level, layout);
                ++rows;
            }
        }
        for (uint8_t s = 0; s < A5_ANN_SAMPLES; ++s) {
            passed &= run_case("K5_A_ann", 5, zero_raster, s, round, order, -1, -1); ++rows;
        }
        delay(1);
    }
    Serial.printf("A5_SUMMARY dataset=%s status=%s rows=%u\r\n", A5_DATASET, passed ? "PASS" : "FAIL", rows);
}

void setup()
{
    Serial.begin(115200);
    Serial.println("A5_MICRO_READY");
}

void loop()
{
    if (Serial.available()) {
        const int received = Serial.read();
        if (received == 'R' || received == 'r') run_suite();
    }
    delay(1);
}
