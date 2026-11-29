#include <stddef.h>
#include <stdint.h>
#include "mnist_snn_int8_weights.h"

#define SNN_FRAME_BYTES ((SNN_INPUTS + 7) / 8)

static int32_t decay(int32_t membrane)
{
    int64_t product = (int64_t)membrane * SNN_BETA_Q15;
    if (product >= 0) {
        return (int32_t)((product + 16384) / 32768);
    }
    return -(int32_t)((-product + 16384) / 32768);
}

static uint8_t advance(int32_t *membrane, int32_t current)
{
    int32_t updated = decay(*membrane) + current;
    uint8_t fired = updated >= SNN_THRESHOLD;
    *membrane = updated - fired * SNN_THRESHOLD;
    return fired;
}

static void readout(const int32_t *count, int32_t *logits)
{
    for (size_t label = 0; label < SNN_OUTPUTS; ++label) {
        int32_t score = snn_output_bias[label];
        for (size_t neuron = 0; neuron < SNN_HIDDEN; ++neuron) {
            score += snn_output_weight[label][neuron] * count[neuron];
        }
        logits[label] = score;
    }
}

/* Input is [time][feature / 8], with feature 0 in the least significant bit. */
void mnist_snn_int8_infer_var(const uint8_t *raster, size_t steps, int32_t *logits,
                             uint8_t *hidden_spikes, int32_t *final_membrane)
{
    uint8_t input[SNN_INPUTS];
    int32_t membrane[SNN_HIDDEN] = {0};
    int32_t count[SNN_HIDDEN] = {0};
    for (size_t step = 0; step < steps; ++step) {
        const uint8_t *frame = raster + step * SNN_FRAME_BYTES;
        for (size_t feature = 0; feature < SNN_INPUTS; ++feature) {
            input[feature] = (frame[feature / 8] >> (feature % 8)) & 1u;
        }
        for (size_t neuron = 0; neuron < SNN_HIDDEN; ++neuron) {
            int32_t current = snn_hidden_bias[neuron];
            for (size_t feature = 0; feature < SNN_INPUTS; ++feature) {
                current += snn_hidden_weight[neuron][feature] * input[feature];
            }
            uint8_t fired = advance(&membrane[neuron], current);
            count[neuron] += fired;
            hidden_spikes[step * SNN_HIDDEN + neuron] = fired;
        }
    }
    for (size_t neuron = 0; neuron < SNN_HIDDEN; ++neuron) {
        final_membrane[neuron] = membrane[neuron];
    }
    readout(count, logits);
}

/* Enumerate input events. A silent input frame still applies bias and decay. */
void mnist_snn_int8_sparse_var(const uint8_t *raster, size_t steps, int32_t *logits,
                              uint8_t *hidden_spikes, int32_t *final_membrane)
{
    uint16_t active[SNN_INPUTS];
    int32_t membrane[SNN_HIDDEN] = {0};
    int32_t count[SNN_HIDDEN] = {0};
    for (size_t step = 0; step < steps; ++step) {
        const uint8_t *frame = raster + step * SNN_FRAME_BYTES;
        size_t events = 0;
        for (size_t byte = 0; byte < SNN_FRAME_BYTES; ++byte) {
            unsigned int bits = frame[byte];
            if (SNN_INPUTS % 8 && byte == SNN_FRAME_BYTES - 1) {
                bits &= (1u << (SNN_INPUTS % 8)) - 1u;
            }
            while (bits) {
                active[events++] = (uint16_t)(byte * 8 + __builtin_ctz(bits));
                bits &= bits - 1;
            }
        }
        for (size_t neuron = 0; neuron < SNN_HIDDEN; ++neuron) {
            int32_t current = snn_hidden_bias[neuron];
            for (size_t event = 0; event < events; ++event) {
                current += snn_hidden_weight[neuron][active[event]];
            }
            uint8_t fired = advance(&membrane[neuron], current);
            count[neuron] += fired;
            hidden_spikes[step * SNN_HIDDEN + neuron] = fired;
        }
    }
    for (size_t neuron = 0; neuron < SNN_HIDDEN; ++neuron) {
        final_membrane[neuron] = membrane[neuron];
    }
    readout(count, logits);
}
