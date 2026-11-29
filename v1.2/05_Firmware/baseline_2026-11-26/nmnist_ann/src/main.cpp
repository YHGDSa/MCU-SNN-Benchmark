#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "ann_model.h"
#include "ann_vectors.h"

static uint32_t cycles(void)
{
    uint32_t value;
    asm volatile("rsr.ccount %0" : "=a"(value) : : "memory");
    return value;
}

void setup(void)
{
    Serial.begin(115200);
    delay(200);
    uint32_t passed = 0;
    int8_t output[ANN_OUTPUT_SIZE];
    Serial.printf("ESP32_ANN_SELFTEST clock_hz=%lu vectors=%u runtime=portable_int8_fc\r\n",
                  (unsigned long)(getCpuFrequencyMhz() * 1000000UL), ANN_VECTOR_COUNT);
    for (uint32_t i = 0; i < ANN_VECTOR_COUNT; ++i) {
        const int8_t *input = ann_vector_inputs + (size_t)i * ANN_INPUT_SIZE;
        const int8_t *expected = ann_vector_expected + (size_t)i * ANN_OUTPUT_SIZE;
        uint32_t start = cycles();
        ann_infer(input, output);
        uint32_t elapsed = cycles() - start;
        uint32_t digest = ann_fnv1a(output, ANN_OUTPUT_SIZE);
        bool ok = elapsed != 0 && digest == ann_vector_output_hashes[i] &&
                  memcmp(output, expected, ANN_OUTPUT_SIZE) == 0;
        if (ok) ++passed;
        Serial.printf("%s %s cycles=%lu hash=%lu\r\n", ann_vector_names[i], ok ? "PASS" : "FAIL",
                      (unsigned long)elapsed, (unsigned long)digest);
    }
    Serial.printf("ESP32_ANN_SELFTEST %s %u/%u\r\n", passed == ANN_VECTOR_COUNT ? "PASS" : "FAIL",
                  (unsigned)passed, ANN_VECTOR_COUNT);
}

void loop(void)
{
    delay(1000);
}
