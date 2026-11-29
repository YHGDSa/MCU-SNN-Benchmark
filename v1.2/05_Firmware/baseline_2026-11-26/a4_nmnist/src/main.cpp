#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "mnist_snn_int8_weights.h"
#include "a4_vectors.h"

extern "C" {
void mnist_snn_int8_infer_var(const uint8_t *, size_t, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse_var(const uint8_t *, size_t, int32_t *, uint8_t *, int32_t *);
}

#define A4_DATASET "nmnist"
#define A4_ROUNDS 6

static int32_t logits_b[SNN_OUTPUTS], logits_c[SNN_OUTPUTS];
static uint8_t spikes_b[SNN_STEPS * SNN_HIDDEN], spikes_c[SNN_STEPS * SNN_HIDDEN];
static int32_t membrane_b[SNN_HIDDEN], membrane_c[SNN_HIDDEN];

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

static uint32_t digest(const int32_t *logits, const uint8_t *spikes, const int32_t *membrane, size_t steps)
{
    uint32_t h = hash_words(UINT32_C(2166136261), logits, SNN_OUTPUTS);
    for (size_t i = 0; i < steps * SNN_HIDDEN; ++i) h = hash_byte(h, spikes[i]);
    return hash_words(h, membrane, SNN_HIDDEN);
}

static void run_suite()
{
    bool passed = true;
    unsigned rows = 0;
    Serial.printf("A4_START dataset=%s clock_hz=%lu cases=%u rounds=%u\r\n",
                  A4_DATASET, (unsigned long)(getCpuFrequencyMhz() * 1000000UL),
                  (unsigned)A4_CASE_COUNT, (unsigned)A4_ROUNDS);
    for (uint8_t round = 0; round < A4_ROUNDS; ++round) {
        const bool c_first = (round & 1u) != 0;
        const char *order = c_first ? "CB" : "BC";
        for (uint8_t c = 0; c < A4_CASE_COUNT; ++c) {
            const size_t steps = a4_steps[c];
            uint32_t tb, tc;
            if (c_first) {
                tc = cycles();
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                tc = cycles() - tc;
                tb = cycles();
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                tb = cycles() - tb;
            } else {
                tb = cycles();
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                tb = cycles() - tb;
                tc = cycles();
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                tc = cycles() - tc;
            }
            const uint32_t hb = digest(logits_b, spikes_b, membrane_b, steps);
            const uint32_t hc = digest(logits_c, spikes_c, membrane_c, steps);
            const bool equal = hb == hc &&
                memcmp(logits_b, logits_c, sizeof(logits_b)) == 0 &&
                memcmp(spikes_b, spikes_c, steps * SNN_HIDDEN) == 0 &&
                memcmp(membrane_b, membrane_c, sizeof(membrane_b)) == 0;
            const bool expected = hb == a4_expected_hash[c];
            passed &= equal && expected && tb > 0 && tc > 0;
            Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=B cycles=%lu hash=%lu match=%s expected=%s\r\n",
                          A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                          (unsigned long)tb, (unsigned long)hb, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
            Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=C cycles=%lu hash=%lu match=%s expected=%s\r\n",
                          A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                          (unsigned long)tc, (unsigned long)hc, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
            ++rows; ++rows;
            delay(1);
        }
    }
    Serial.printf("A4_SUMMARY dataset=%s status=%s rows=%u\r\n", A4_DATASET, passed ? "PASS" : "FAIL", rows);
}

void setup()
{
    Serial.begin(115200);
    Serial.println("A4_READY");
}

void loop()
{
    if (Serial.available()) {
        const int received = Serial.read();
        if (received == 'R' || received == 'r') run_suite();
    }
    delay(1);
}
