#include <stdio.h>
#include <string.h>
#include "ann_model.h"
#include "ann_vectors.h"

int main(void)
{
    uint32_t passed = 0;
    for (uint32_t i = 0; i < ANN_VECTOR_COUNT; ++i) {
        int8_t output[ANN_OUTPUT_SIZE];
        const int8_t *input = ann_vector_inputs + (size_t)i * ANN_INPUT_SIZE;
        const int8_t *expected = ann_vector_expected + (size_t)i * ANN_OUTPUT_SIZE;
        uint32_t input_hash = ann_fnv1a(input, ANN_INPUT_SIZE);
        uint32_t output_hash;
        ann_infer(input, output);
        output_hash = ann_fnv1a(output, ANN_OUTPUT_SIZE);
        if (input_hash != ann_vector_input_hashes[i] || output_hash != ann_vector_output_hashes[i] ||
            memcmp(output, expected, ANN_OUTPUT_SIZE) != 0) {
            fprintf(stderr, "FAIL %s input_hash=%lu output_hash=%lu\n", ann_vector_names[i],
                    (unsigned long)input_hash, (unsigned long)output_hash);
            return 1;
        }
        ++passed;
    }
    printf("HOST_ANN_PASS vectors=%u input=%u hidden=%u output=%u\n",
           (unsigned)passed, ANN_INPUT_SIZE, ANN_HIDDEN_SIZE, ANN_OUTPUT_SIZE);
    return 0;
}
