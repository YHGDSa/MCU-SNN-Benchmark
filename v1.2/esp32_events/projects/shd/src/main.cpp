#include <Arduino.h>
#include <stdint.h>
#include "snn_golden.h"

extern "C" {
void mnist_snn_int8_infer(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse(const uint8_t *, int32_t *, uint8_t *, int32_t *);
}

using Engine = void (*)(const uint8_t *, int32_t *, uint8_t *, int32_t *);
static int32_t logits[GOLDEN_CLASSES];
static uint8_t spikes[GOLDEN_STEPS * GOLDEN_HIDDEN];
static int32_t membrane[GOLDEN_HIDDEN];
static unsigned sweep;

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

static uint32_t digest_output()
{
    uint32_t digest = hash_words(UINT32_C(2166136261), logits, GOLDEN_CLASSES);
    for (uint8_t byte : spikes) {
        digest = hash_byte(digest, byte);
    }
    return hash_words(digest, membrane, GOLDEN_HIDDEN);
}

static bool measure(Engine engine, unsigned sample, const char *name)
{
    const int core = xPortGetCoreID();
    const uint32_t start = cycles();
    engine(golden_rasters[sample], logits, spikes, membrane);
    const uint32_t elapsed = cycles() - start;
    const uint32_t digest = digest_output();
    const bool passed = core == xPortGetCoreID() && elapsed != 0 &&
                        digest == golden_hashes[sample];
    Serial.printf("%s %s %s cycles=%lu hash=%lu\r\n",
                  golden_names[sample], name, passed ? "PASS" : "FAIL",
                  static_cast<unsigned long>(elapsed), static_cast<unsigned long>(digest));
    return passed;
}

static void selftest()
{
    bool passed = true;
    Serial.printf("SNN_SELFTEST clock_hz=%lu\r\n",
                  static_cast<unsigned long>(getCpuFrequencyMhz()) * 1000000UL);
    Serial.printf("SNN_ORDER first=%s\r\n", sweep % 2 ? "sparse" : "dense");
    mnist_snn_int8_infer(golden_rasters[0], logits, spikes, membrane);
    mnist_snn_int8_sparse(golden_rasters[0], logits, spikes, membrane);
    for (unsigned i = 0; i < GOLDEN_COUNT; ++i) {
        if ((i + sweep) % 2 == 0) {
            passed &= measure(mnist_snn_int8_infer, i, "dense");
            passed &= measure(mnist_snn_int8_sparse, i, "sparse");
        } else {
            passed &= measure(mnist_snn_int8_sparse, i, "sparse");
            passed &= measure(mnist_snn_int8_infer, i, "dense");
        }
        delay(1);
    }
    ++sweep;
    Serial.println(passed ? "SELFTEST PASS" : "SELFTEST FAIL");
}

void setup()
{
    Serial.begin(115200);
    Serial.println("ESP32_SNN_READY");
}

void loop()
{
    if (Serial.available()) {
        const int received = Serial.read();
        if (received == 'R' || received == 'r') {
            selftest();
        }
    }
    delay(1);
}
