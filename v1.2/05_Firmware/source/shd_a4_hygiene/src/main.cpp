#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "mnist_snn_int8_weights.h"
#include "a4_vectors.h"
#include "ann_model.h"
#include "ann_real_vectors.h"

extern "C" {
void mnist_snn_int8_infer_var(const uint8_t *, size_t, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse_var(const uint8_t *, size_t, int32_t *, uint8_t *, int32_t *);
void ann_infer(const int8_t *, int8_t *);
uint32_t ann_fnv1a(const int8_t *, uint32_t);
}

#define A4_DATASET "shd"
#define A4_ROUNDS 6

static int32_t logits_b[SNN_OUTPUTS], logits_c[SNN_OUTPUTS];
static uint8_t spikes_b[SNN_STEPS * SNN_HIDDEN], spikes_c[SNN_STEPS * SNN_HIDDEN];
static int32_t membrane_b[SNN_HIDDEN], membrane_c[SNN_HIDDEN];
static int8_t ann_out[ANN_OUTPUT_SIZE];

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
            const uint8_t sample = a4_sample_index[c];
            uint32_t ta, tb, tc;
            ann_infer(ann_real_inputs[sample], ann_out);
            noInterrupts();
            ta = cycles();
            ann_infer(ann_real_inputs[sample], ann_out);
            ta = cycles() - ta;
            interrupts();
            const uint32_t ha = ann_fnv1a(ann_out, ANN_OUTPUT_SIZE);
            const uint32_t ia = ann_fnv1a(ann_real_inputs[sample], ANN_INPUT_SIZE);
            const bool a_ok = ha == ann_real_hashes[sample] && ia == ann_real_input_hashes[sample] && ta > 0;
            passed &= a_ok;
            Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=A cycles=%lu hash=%lu input_hash=%lu match=%s expected=%s\r\n",
                          A4_DATASET, (unsigned)steps, (unsigned)sample, (unsigned)round, order,
                          (unsigned long)ta, (unsigned long)ha, (unsigned long)ia,
                          a_ok ? "PASS" : "FAIL", a_ok ? "PASS" : "FAIL");
            if (c_first) {
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                noInterrupts(); tc = cycles();
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                tc = cycles() - tc; interrupts();
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                noInterrupts(); tb = cycles();
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                tb = cycles() - tb; interrupts();
            } else {
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                noInterrupts(); tb = cycles();
                mnist_snn_int8_infer_var(a4_rasters[c], steps, logits_b, spikes_b, membrane_b);
                tb = cycles() - tb; interrupts();
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                noInterrupts(); tc = cycles();
                mnist_snn_int8_sparse_var(a4_rasters[c], steps, logits_c, spikes_c, membrane_c);
                tc = cycles() - tc; interrupts();
            }
            const uint32_t hb = digest(logits_b, spikes_b, membrane_b, steps);
            const uint32_t hc = digest(logits_c, spikes_c, membrane_c, steps);
            const bool equal = hb == hc &&
                memcmp(logits_b, logits_c, sizeof(logits_b)) == 0 &&
                memcmp(spikes_b, spikes_c, steps * SNN_HIDDEN) == 0 &&
                memcmp(membrane_b, membrane_c, sizeof(membrane_b)) == 0;
            const bool expected = hb == a4_expected_hash[c];
            passed &= equal && expected && tb > 0 && tc > 0;
            if (c_first) {
                Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=C cycles=%lu hash=%lu match=%s expected=%s\r\n",
                              A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                              (unsigned long)tc, (unsigned long)hc, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
                Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=B cycles=%lu hash=%lu match=%s expected=%s\r\n",
                              A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                              (unsigned long)tb, (unsigned long)hb, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
            } else {
                Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=B cycles=%lu hash=%lu match=%s expected=%s\r\n",
                              A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                              (unsigned long)tb, (unsigned long)hb, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
                Serial.printf("A4_ROW dataset=%s T=%u sample=%u round=%u order=%s engine=C cycles=%lu hash=%lu match=%s expected=%s\r\n",
                              A4_DATASET, (unsigned)steps, (unsigned)a4_sample_index[c], (unsigned)round, order,
                              (unsigned long)tc, (unsigned long)hc, equal ? "PASS" : "FAIL", expected ? "PASS" : "FAIL");
            }
            ++rows; ++rows; ++rows;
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
