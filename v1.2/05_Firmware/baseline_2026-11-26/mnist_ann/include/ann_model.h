#ifndef ANN_MODEL_H
#define ANN_MODEL_H
#ifdef __cplusplus
extern "C" {
#endif
#include <stdint.h>
#define ANN_INPUT_SIZE 784
#define ANN_HIDDEN_SIZE 128
#define ANN_OUTPUT_SIZE 10
#define ANN_LAYER_COUNT 2
typedef struct {
    const int8_t *weight;
    const int32_t *bias;
    int32_t input_zero;
    int32_t output_zero;
    uint32_t multiplier_q31;
    int32_t shift;
    uint8_t relu;
} AnnLayer;
extern const AnnLayer ann_layers[ANN_LAYER_COUNT];
void ann_infer(const int8_t *input, int8_t *output);
uint32_t ann_fnv1a(const int8_t *data, uint32_t length);
#ifdef __cplusplus
}
#endif
#endif
