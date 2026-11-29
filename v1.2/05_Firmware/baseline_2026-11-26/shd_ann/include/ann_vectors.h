#ifndef ANN_VECTORS_H
#define ANN_VECTORS_H
#ifdef __cplusplus
extern "C" {
#endif
#include <stdint.h>
#define ANN_VECTOR_COUNT 122
extern const char * const ann_vector_names[ANN_VECTOR_COUNT];
extern const int8_t ann_vector_inputs[];
extern const int8_t ann_vector_expected[];
extern const uint32_t ann_vector_input_hashes[ANN_VECTOR_COUNT];
extern const uint32_t ann_vector_output_hashes[ANN_VECTOR_COUNT];
#ifdef __cplusplus
}
#endif
#endif
