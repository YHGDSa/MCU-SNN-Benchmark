#include "ann_model.h"
#include <limits.h>

static int64_t clamp_i64(int64_t value, int64_t low, int64_t high)
{
    return value < low ? low : (value > high ? high : value);
}

/* Arithmetic right shift, including negative values, independent of C implementation. */
static int64_t floor_shift(int64_t value, uint32_t shift)
{
    if (shift == 0) return value;
    if (value >= 0) return value >> shift;
    return -(((-value) + (((int64_t)1 << shift) - 1)) >> shift);
}

static int8_t requantize(int64_t accumulator, const AnnLayer *layer)
{
    int64_t product;
    int64_t value;
    int32_t total_shift = 31 - layer->shift;
    accumulator = clamp_i64(accumulator, INT32_MIN, INT32_MAX);
    product = accumulator * (int64_t)layer->multiplier_q31;
    if (total_shift > 0) {
        value = floor_shift(product + (((int64_t)1 << (total_shift - 1))), (uint32_t)total_shift);
    } else if (total_shift < 0) {
        value = product << (-total_shift);
    } else {
        value = product;
    }
    value = clamp_i64(value, INT32_MIN, INT32_MAX) + layer->output_zero;
    if (layer->relu && value < layer->output_zero) value = layer->output_zero;
    return (int8_t)clamp_i64(value, INT8_MIN, INT8_MAX);
}

void ann_infer(const int8_t *input, int8_t *output)
{
    int8_t hidden[ANN_HIDDEN_SIZE];
    const int8_t *current = input;
    int8_t *next = hidden;
    for (uint32_t layer_index = 0; layer_index < ANN_LAYER_COUNT; ++layer_index) {
        const AnnLayer *layer = &ann_layers[layer_index];
        uint32_t outputs = layer_index == 0 ? ANN_HIDDEN_SIZE : ANN_OUTPUT_SIZE;
        uint32_t inputs = layer_index == 0 ? ANN_INPUT_SIZE : ANN_HIDDEN_SIZE;
        for (uint32_t row = 0; row < outputs; ++row) {
            int64_t accumulator = layer->bias[row];
            const int8_t *weight = layer->weight + (size_t)row * inputs;
            for (uint32_t column = 0; column < inputs; ++column) {
                accumulator += (int64_t)((int32_t)current[column] - layer->input_zero) * weight[column];
            }
            next[row] = requantize(accumulator, layer);
        }
        current = next;
        next = output;
    }
}

uint32_t ann_fnv1a(const int8_t *data, uint32_t length)
{
    uint32_t hash = UINT32_C(2166136261);
    for (uint32_t i = 0; i < length; ++i) {
        hash = (hash ^ (uint8_t)data[i]) * UINT32_C(16777619);
    }
    return hash;
}
