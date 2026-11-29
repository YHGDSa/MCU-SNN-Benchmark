#include <stdbool.h>
#include <stdint.h>
#include "stm32f4xx.h"
#include "snn_golden.h"
#ifdef SNN_WITH_ANN
#include <string.h>
#include "ann_mnist.h"
#include "ann_mnist_data.h"
#include "ann_golden.h"
#endif

typedef void (*engine_t)(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_infer(const uint8_t *, int32_t *, uint8_t *, int32_t *);
void mnist_snn_int8_sparse(const uint8_t *, int32_t *, uint8_t *, int32_t *);

static int32_t logits[GOLDEN_CLASSES];
static uint8_t spikes[GOLDEN_STEPS * GOLDEN_HIDDEN];
static int32_t membrane[GOLDEN_HIDDEN];
#ifdef SNN_WITH_ANN
static _Alignas(32) uint8_t ann_activations[AI_ANN_MNIST_DATA_ACTIVATIONS_SIZE];
static ai_handle ann_network;
static ai_buffer *ann_input;
static ai_buffer *ann_output;
#endif

static uint32_t clock_start(void)
{
    RCC->CR |= RCC_CR_HSEON;
    for (uint32_t count = 0; count < 1000000; ++count) {
        if (RCC->CR & RCC_CR_HSERDY) {
            RCC->APB1ENR |= RCC_APB1ENR_PWREN;
            (void)RCC->APB1ENR;
            PWR->CR |= PWR_CR_VOS;
            FLASH->ACR = FLASH_ACR_LATENCY_5WS | FLASH_ACR_PRFTEN |
                         FLASH_ACR_ICEN | FLASH_ACR_DCEN;
            RCC->PLLCFGR = 8u | (336u << 6) | RCC_PLLCFGR_PLLSRC_HSE | (4u << 24);
            RCC->CR |= RCC_CR_PLLON;
            for (uint32_t wait = 0; wait < 1000000; ++wait) {
                if (RCC->CR & RCC_CR_PLLRDY) {
                    RCC->CFGR = RCC_CFGR_PPRE1_DIV4 | RCC_CFGR_PPRE2_DIV2 |
                                RCC_CFGR_SW_PLL;
                    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {}
                    return 168000000;
                }
            }
            break;
        }
    }
    return 16000000;
}

static void uart_start(uint32_t clock_hz)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
    RCC->APB2ENR |= RCC_APB2ENR_USART1EN;
    (void)RCC->APB2ENR;
    GPIOA->MODER = (GPIOA->MODER & ~((3u << 18) | (3u << 20))) |
                   (2u << 18) | (2u << 20);
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~((15u << 4) | (15u << 8))) |
                    (7u << 4) | (7u << 8);
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(3u << 20)) | (1u << 20);
    uint32_t peripheral_hz = clock_hz == 168000000 ? clock_hz / 2 : clock_hz;
    USART1->BRR = (peripheral_hz + 57600) / 115200;
    USART1->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE;
}

static void write_text(const char *text)
{
    for (; *text; ++text) {
        while (!(USART1->SR & USART_SR_TXE)) {}
        USART1->DR = (uint8_t)*text;
    }
}

static void write_uint(uint32_t value)
{
    char buffer[11];
    char *cursor = buffer + sizeof(buffer) - 1;
    *cursor = '\0';
    do {
        *--cursor = (char)('0' + value % 10);
        value /= 10;
    } while (value);
    write_text(cursor);
}

static uint32_t hash_byte(uint32_t hash, uint8_t byte)
{
    return (hash ^ byte) * UINT32_C(16777619);
}

static uint32_t hash_words(uint32_t hash, const int32_t *words, unsigned int count)
{
    for (unsigned int i = 0; i < count; ++i) {
        uint32_t word = (uint32_t)words[i];
        for (unsigned int byte = 0; byte < 4; ++byte) {
            hash = hash_byte(hash, (uint8_t)(word >> (byte * 8)));
        }
    }
    return hash;
}

static uint32_t output_hash(void)
{
    uint32_t hash = hash_words(UINT32_C(2166136261), logits, GOLDEN_CLASSES);
    for (unsigned int i = 0; i < sizeof(spikes); ++i) {
        hash = hash_byte(hash, spikes[i]);
    }
    return hash_words(hash, membrane, GOLDEN_HIDDEN);
}

static bool run_engine(engine_t engine, unsigned int sample, const char *name)
{
    uint32_t start = DWT->CYCCNT;
    engine(golden_rasters[sample], logits, spikes, membrane);
    uint32_t cycles = DWT->CYCCNT - start;
    uint32_t hash = output_hash();
    bool matches = hash == golden_hashes[sample];
    write_text(golden_names[sample]);
    write_text(" ");
    write_text(name);
    write_text(matches ? " PASS cycles=" : " FAIL cycles=");
    write_uint(cycles);
    write_text(" hash=");
    write_uint(hash);
    write_text("\r\n");
    return matches;
}

#ifdef SNN_WITH_ANN
static bool init_ann(void)
{
    /* The STM32 X-CUBE-AI runtime uses the hardware CRC peripheral. */
    RCC->AHB1ENR |= RCC_AHB1ENR_CRCEN;
    (void)RCC->AHB1ENR;
    CRC->CR = CRC_CR_RESET;
    const ai_handle activations[] = {AI_HANDLE_PTR(ann_activations)};
    ai_error error = ai_ann_mnist_create_and_init(&ann_network, activations, NULL);
    if (error.type != AI_ERROR_NONE) {
        write_text("ANN_INIT error_type=");
        write_uint(error.type);
        write_text(" error_code=");
        write_uint(error.code);
        write_text("\r\n");
        return false;
    }
    ann_input = ai_ann_mnist_inputs_get(ann_network, NULL);
    ann_output = ai_ann_mnist_outputs_get(ann_network, NULL);
    return ann_input && ann_input->data && ann_output && ann_output->data;
}

static bool run_ann(unsigned int sample)
{
    memcpy(ann_input->data, ann_inputs[sample], sizeof(ann_inputs[sample]));
    uint32_t start = DWT->CYCCNT;
    ai_i32 batches = ai_ann_mnist_run(ann_network, ann_input, ann_output);
    uint32_t cycles = DWT->CYCCNT - start;
    const int8_t *scores = ann_output->data;
    bool matches = batches == 1 &&
                   memcmp(scores, ann_outputs[sample], sizeof(ann_outputs[sample])) == 0;
    uint32_t hash = UINT32_C(2166136261);
    for (unsigned int i = 0; i < sizeof(ann_outputs[sample]); ++i) {
        hash = hash_byte(hash, (uint8_t)scores[i]);
    }
    write_text(golden_names[sample]);
    write_text(matches ? " ann PASS cycles=" : " ann FAIL cycles=");
    write_uint(cycles);
    write_text(" hash=");
    write_uint(hash);
    write_text("\r\n");
    return matches;
}
#endif

static void selftest(uint32_t clock_hz)
{
    write_text("SNN_SELFTEST clock_hz=");
    write_uint(clock_hz);
    write_text("\r\n");
#ifdef SNN_ALTERNATING_ORDER
    static bool reverse = false;
    write_text(reverse ? "SNN_ORDER first=sparse\r\n" : "SNN_ORDER first=dense\r\n");
#endif
    bool matches = true;
    for (unsigned int sample = 0; sample < GOLDEN_COUNT; ++sample) {
#ifdef SNN_ALTERNATING_ORDER
        bool sparse_first = reverse ^ ((sample & 1u) != 0);
#endif
#ifdef SNN_WITH_ANN
        if (!sparse_first && sample < ANN_GOLDEN_COUNT) {
            matches &= run_ann(sample);
        }
#endif
#ifdef SNN_ALTERNATING_ORDER
        if (sparse_first) {
            matches &= run_engine(mnist_snn_int8_sparse, sample, "sparse");
            matches &= run_engine(mnist_snn_int8_infer, sample, "dense");
        } else
#endif
        {
            matches &= run_engine(mnist_snn_int8_infer, sample, "dense");
            matches &= run_engine(mnist_snn_int8_sparse, sample, "sparse");
        }
#ifdef SNN_WITH_ANN
        if (sparse_first && sample < ANN_GOLDEN_COUNT) {
            matches &= run_ann(sample);
        }
#endif
    }
#ifdef SNN_ALTERNATING_ORDER
    reverse = !reverse;
#endif
    if (DWT->CYCCNT == 0) {
        write_text("DWT cycle counter unavailable\r\n");
        matches = false;
    }
    write_text(matches ? "SELFTEST PASS\r\n" : "SELFTEST FAIL\r\n");
}

int main(void)
{
    uint32_t clock_hz = clock_start();
    uart_start(clock_hz);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
#ifdef SNN_WITH_ANN
    if (!init_ann()) {
        write_text("ANN_INIT FAIL\r\n");
        while (true) {}
    }
#endif
    selftest(clock_hz);
    while (true) {
        if (USART1->SR & USART_SR_RXNE) {
            uint8_t byte = (uint8_t)USART1->DR;
            if (byte == 'R' || byte == 'r') {
                selftest(clock_hz);
            }
        }
    }
}
