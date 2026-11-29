/**
  ******************************************************************************
  * @file    ann_mnist_data_params.h
  * @author  AST Embedded Analytics Research Platform
  * @date    Wed Nov 25 08:35:08 2026
  * @brief   AI Tool Automatic Code Generator for Embedded NN computing
  ******************************************************************************
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  ******************************************************************************
  */

#ifndef ANN_MNIST_DATA_PARAMS_H
#define ANN_MNIST_DATA_PARAMS_H
#pragma once

#include "ai_platform.h"

/*
#define AI_ANN_MNIST_DATA_WEIGHTS_PARAMS \
  (AI_HANDLE_PTR(&ai_ann_mnist_data_weights_params[1]))
*/

#define AI_ANN_MNIST_DATA_CONFIG               (NULL)


#define AI_ANN_MNIST_DATA_ACTIVATIONS_SIZES \
  { 7000, }
#define AI_ANN_MNIST_DATA_ACTIVATIONS_SIZE     (7000)
#define AI_ANN_MNIST_DATA_ACTIVATIONS_COUNT    (1)
#define AI_ANN_MNIST_DATA_ACTIVATION_1_SIZE    (7000)



#define AI_ANN_MNIST_DATA_WEIGHTS_SIZES \
  { 148904, }
#define AI_ANN_MNIST_DATA_WEIGHTS_SIZE         (148904)
#define AI_ANN_MNIST_DATA_WEIGHTS_COUNT        (1)
#define AI_ANN_MNIST_DATA_WEIGHT_1_SIZE        (148904)



#define AI_ANN_MNIST_DATA_ACTIVATIONS_TABLE_GET() \
  (&g_ann_mnist_activations_table[1])

extern ai_handle g_ann_mnist_activations_table[1 + 2];



#define AI_ANN_MNIST_DATA_WEIGHTS_TABLE_GET() \
  (&g_ann_mnist_weights_table[1])

extern ai_handle g_ann_mnist_weights_table[1 + 2];


#endif    /* ANN_MNIST_DATA_PARAMS_H */
