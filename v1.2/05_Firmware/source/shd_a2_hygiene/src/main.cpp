#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "snn_golden.h"
#include "ann_model.h"
#include "ann_real_vectors.h"

extern "C" {
void mnist_snn_int8_infer(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void ann_infer(const int8_t *, int8_t *);
uint32_t ann_fnv1a(const int8_t *, uint32_t);
}

#define A2_DATASET_NAME "shd"
#define A2_SAMPLE_COUNT ANN_REAL_COUNT
#define A2_ROUNDS 6

using Engine = void (*)(const uint8_t *, int32_t *, uint8_t *, int32_t *);
static int32_t logits[GOLDEN_CLASSES];
static uint8_t spikes[GOLDEN_STEPS * GOLDEN_HIDDEN];
static int32_t membrane[GOLDEN_HIDDEN];
static int8_t ann_out[ANN_OUTPUT_SIZE];

/* Six orders, each engine appears in every position twice. */
static const uint8_t ORDERS[A2_ROUNDS][3] = {
    {0, 1, 2}, {2, 1, 0}, {1, 0, 2}, {2, 0, 1}, {0, 2, 1}, {1, 2, 0}
};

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
    uint32_t digest = hash_words(UINT32_C(2166136261), logits, GOLDEN_CLASSES);
    for (uint8_t byte : spikes) {
        digest = hash_byte(digest, byte);
    }
    return hash_words(digest, membrane, GOLDEN_HIDDEN);
}

static void warm_engine(uint8_t engine, uint8_t sample)
{
    if (engine == 0) {
        ann_infer(ann_real_inputs[sample], ann_out);
    } else {
        Engine fn = engine == 1 ? mnist_snn_int8_infer : mnist_snn_int8_sparse;
        fn(golden_rasters[sample], logits, spikes, membrane);
    }
}

static bool run_engine(uint8_t engine, uint8_t sample, uint8_t round, const char *round_order)
{
    warm_engine(engine, sample);
    const char *name = engine == 0 ? "A" : (engine == 1 ? "B" : "C");
    const uint32_t input_hash = engine == 0
        ? ann_fnv1a(ann_real_inputs[sample], ANN_INPUT_SIZE)
        : 0;
    noInterrupts();
    const uint32_t start = cycles();
    if (engine == 0) {
        ann_infer(ann_real_inputs[sample], ann_out);
    } else {
        Engine fn = engine == 1 ? mnist_snn_int8_infer : mnist_snn_int8_sparse;
        fn(golden_rasters[sample], logits, spikes, membrane);
    }
    const uint32_t elapsed = cycles() - start;
    interrupts();
    bool passed;
    uint32_t digest;
    if (engine == 0) {
        digest = ann_fnv1a(ann_out, ANN_OUTPUT_SIZE);
        passed = elapsed != 0 && input_hash == ann_real_input_hashes[sample] &&
                 digest == ann_real_hashes[sample] &&
                 memcmp(ann_out, ann_real_expected[sample], ANN_OUTPUT_SIZE) == 0;
    } else {
        digest = digest_snn();
        passed = elapsed != 0 && digest == golden_hashes[sample];
    }
    Serial.printf("A2_ROW dataset=%s round=%u order=%s sample=%s engine=%s status=%s cycles=%lu hash=%lu input_hash=%lu\r\n",
                  A2_DATASET_NAME, (unsigned)round, round_order, golden_names[sample], name,
                  passed ? "PASS" : "FAIL", (unsigned long)elapsed,
                  (unsigned long)digest, (unsigned long)input_hash);
    return passed;
}

static void run_single(uint8_t engine)
{
    const char *name = engine == 0 ? "A" : (engine == 1 ? "B" : "C");
    bool passed = true;
    unsigned total = 0;
    Serial.printf("A2_SINGLE_START dataset=%s engine=%s samples=%u rounds=%u\r\n",
                  A2_DATASET_NAME, name, (unsigned)A2_SAMPLE_COUNT, (unsigned)A2_ROUNDS);
    for (uint8_t round = 0; round < A2_ROUNDS; ++round) {
        for (uint8_t sample = 0; sample < A2_SAMPLE_COUNT; ++sample) {
            passed &= run_engine(engine, sample, round, "single");
            ++total;
        }
    }
    Serial.printf("A2_SINGLE_SUMMARY dataset=%s engine=%s status=%s rows=%u\r\n",
                  A2_DATASET_NAME, name, passed ? "PASS" : "FAIL", total);
}

static void run_suite()
{
    bool passed = true;
    unsigned total = 0;
    Serial.printf("A2_START dataset=%s clock_hz=%lu samples=%u rounds=%u engines=A,B,C\r\n",
                  A2_DATASET_NAME,
                  (unsigned long)(getCpuFrequencyMhz() * 1000000UL),
                  (unsigned)A2_SAMPLE_COUNT, (unsigned)A2_ROUNDS);

    /* Warm-up outside the measured rounds. */
    ann_infer(ann_real_inputs[0], ann_out);
    mnist_snn_int8_infer(golden_rasters[0], logits, spikes, membrane);
    mnist_snn_int8_sparse(golden_rasters[0], logits, spikes, membrane);
    delay(10);

    for (uint8_t round = 0; round < A2_ROUNDS; ++round) {
        char order_text[4] = {'A' + ORDERS[round][0], 'A' + ORDERS[round][1], 'A' + ORDERS[round][2], 0};
        for (uint8_t sample = 0; sample < A2_SAMPLE_COUNT; ++sample) {
            for (uint8_t step = 0; step < 3; ++step) {
                passed &= run_engine(ORDERS[round][step], sample, round, order_text);
                ++total;
            }
            delay(1);
        }
    }
    Serial.printf("A2_SUMMARY dataset=%s status=%s checks=%u/%u\r\n",
                  A2_DATASET_NAME, passed ? "PASS" : "FAIL", passed ? total : 0, total);
}

void setup()
{
    Serial.begin(115200);
    Serial.println("A2_ABC_READY");
}

void loop()
{
    if (Serial.available()) {
        const int received = Serial.read();
        if (received == 'R' || received == 'r') {
            run_suite();
        } else if (received == 'A' || received == 'a') {
            run_single(0);
        } else if (received == 'B' || received == 'b') {
            run_single(1);
        } else if (received == 'C' || received == 'c') {
            run_single(2);
        }
    }
    delay(1);
}
