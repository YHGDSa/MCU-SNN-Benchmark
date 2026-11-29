#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "snn_golden.h"

extern "C" {
void mnist_snn_int8_infer(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse(const uint8_t *, int32_t *, uint8_t *, int32_t *);
}

#define A6_DATASET "nmnist"
#define A6_ENGINE_NAME "B"

static int32_t logits[GOLDEN_CLASSES];
static uint8_t spikes[GOLDEN_STEPS * GOLDEN_HIDDEN];
static int32_t membrane[GOLDEN_HIDDEN];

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
    for (uint8_t byte : spikes) digest = hash_byte(digest, byte);
    return hash_words(digest, membrane, GOLDEN_HIDDEN);
}

void setup()
{
    Serial.begin(115200);
    Serial.printf("A6_READY dataset=%s engine=%s\r\n", A6_DATASET, A6_ENGINE_NAME);
}

void loop()
{
    if (Serial.available()) {
        const int received = Serial.read();
        if (received == 'R' || received == 'r') {
            const uint32_t start = cycles();
#if defined(A6_ENGINE_B)
            mnist_snn_int8_infer(golden_rasters[0], logits, spikes, membrane);
#else
            mnist_snn_int8_sparse(golden_rasters[0], logits, spikes, membrane);
#endif
            const uint32_t elapsed = cycles() - start;
            Serial.printf("A6_RESULT dataset=%s engine=%s cycles=%lu hash=%lu\r\n",
                          A6_DATASET, A6_ENGINE_NAME, (unsigned long)elapsed,
                          (unsigned long)digest_snn());
        }
    }
    delay(1);
}
