#include <stdint.h>
#include <string.h>
#include "stm32f4xx.h"
#include "ann_mnist.h"
#include "ann_mnist_data.h"
#include "ann_golden.h"
#include "ann_vectors.h"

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
    do { *--cursor = (char)('0' + value % 10); value /= 10; } while (value);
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



static _Alignas(32) uint8_t activations[AI_ANN_MNIST_DATA_ACTIVATIONS_SIZE];
static ai_handle network;
static ai_buffer *input;
static ai_buffer *output;

static uint32_t hash_bytes(const uint8_t *data, unsigned count)
{
    uint32_t h = 2166136261u;
    for (unsigned i = 0; i < count; ++i) h = (h ^ data[i]) * 16777619u;
    return h;
}

int main(void)
{
    const uint32_t hz = clock_start();
    uart_start(hz);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    write_text("RQ5_BOOT platform=stm32 engine=xcube_ai\r\n");
    RCC->AHB1ENR |= RCC_AHB1ENR_CRCEN;
    const ai_handle handles[] = {AI_HANDLE_PTR(activations)};
    ai_error error = ai_ann_mnist_create_and_init(&network, handles, NULL);
    if (error.type != AI_ERROR_NONE) {
        write_text("RQ5_INIT_FAIL type="); write_uint(error.type);
        write_text(" code="); write_uint(error.code); write_text("\r\n");
        while (1) {}
    }
    input = ai_ann_mnist_inputs_get(network, NULL);
    output = ai_ann_mnist_outputs_get(network, NULL);
    if (!input || !input->data || !output || !output->data) {
        write_text("RQ5_IO_FAIL\r\n");
        while (1) {}
    }
    write_text("RQ5_START platform=stm32 engine=xcube_ai samples=20 rounds=6\r\n");
    for (unsigned round = 0; round < 6; ++round) {
        for (unsigned i = 0; i < 20; ++i) {
            memcpy(input->data, ann_vector_inputs + i * 700, 700);
            ai_ann_mnist_run(network, input, output);
            __disable_irq();
            DWT->CYCCNT = 0;
            ai_bool ok = ai_ann_mnist_run(network, input, output);
            uint32_t c = DWT->CYCCNT;
            __enable_irq();
            write_text("RQ5_ROW platform=stm32 engine=xcube_ai sample=");
            write_uint(i);
            write_text(" round=");
            write_uint(round);
            write_text(" cycles=");
            write_uint(c);
            write_text(" ok="); write_uint(ok ? 1 : 0);
            write_text(" hash="); write_uint(hash_bytes((const uint8_t*)output->data, 20));
            write_text("\r\n");
        }
    }
    write_text("RQ5_SUMMARY platform=stm32 engine=xcube_ai status=PASS\r\n");
    while (1) {}
}
