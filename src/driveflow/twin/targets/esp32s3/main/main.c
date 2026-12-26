/*
 * main.c - ESP32-S3 in the SPADE motor twin: speed reference (1 ms), residual detector (100 ms) and host port
 * (lowest priority). Every task, stack and queue is static. This board has no current loop and no path to the
 * gates: the only thing it can send to the C2000 is a speed reference.
 *
 * NOT EXECUTED ON A BOARD. Host port, UART0 at 115200 8N1:
 *   "SPV1" + n (u32) + n x (7 float32, flags u32, speed reference float32)  ->  "SPR1" + n + n x (3 float32, u32)
 *       replays n control periods through the same core the C2000 runs (criterion C3, in QEMU);
 *   "SPW1" + n (u32) + n x 30 float32               ->  "SPX1" + n + n x (score float32, backup float32, network u32)
 *       runs a new detector over n residual windows (criterion D3, in QEMU);
 *   "SPS1" -> "SPT1" + 7 u32: counters of the tasks and the last detector score.
 */
#include <string.h>
#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "spade_dnet.h"
#include "spade_dnet_table.h"
#include "spade_link.h"
#include "spade_params.h"

#define HOST_UART UART_NUM_0
#define LINK_UART UART_NUM_1 /* to the C2000. Its pins are NOT ASSIGNED: the wiring is not defined */
#define STACK_WORDS 4096
#define SLOPE_RAD_S_PER_MS 0.5f

typedef struct {
    float v[7];
    uint32_t flags;
    float omega_ref;
} vector_t;

static StaticTask_t reference_tcb, detector_tcb, host_tcb;
static StackType_t reference_stack[STACK_WORDS], detector_stack[STACK_WORDS], host_stack[STACK_WORDS];
static StaticQueue_t window_queue_state;
static uint8_t window_queue_storage[2 * sizeof(spade_window_t)];
static QueueHandle_t window_queue;

static volatile uint32_t reference_runs, reference_late, detector_runs, windows_seen, link_rejected;
static volatile float detector_score = -1.0f, omega_request = 0.0f;

/* 1 ms: slope-limited speed reference out, windows of the residual in. */
static void reference_task(void *arg)
{
    static spade_link_rx_t rx;
    TickType_t wake = xTaskGetTickCount();
    int64_t previous = esp_timer_get_time();
    uint16_t sequence = 0;
    float ref = 0.0f;

    (void)arg;
    spade_link_rx_init(&rx);
    for (;;) {
        uint16_t frame[SPADE_LINK_OVERHEAD + 4];
        uint8_t out[SPADE_LINK_OVERHEAD + 4], in[64];
        float step = omega_request - ref;
        int64_t t = esp_timer_get_time();
        int n, i;

        if (t - previous > 2000)
            reference_late += 1;
        previous = t;
        ref += step > SLOPE_RAD_S_PER_MS ? SLOPE_RAD_S_PER_MS : (step < -SLOPE_RAD_S_PER_MS ? -SLOPE_RAD_S_PER_MS : step);
        n = (int)spade_link_encode(SPADE_LINK_REFERENCE, sequence++, &ref, 1, frame);
        for (i = 0; i < n; i++)
            out[i] = (uint8_t)frame[i];
        uart_tx_chars(LINK_UART, (const char *)out, (uint32_t)n); /* never blocks */
        n = uart_read_bytes(LINK_UART, in, sizeof in, 0);
        for (i = 0; i < n; i++) {
            if (spade_link_rx(&rx, in[i]) != 0 && rx.type == SPADE_LINK_WINDOW && rx.floats == SPADE_WINDOW_FLOATS) {
                spade_window_t w;

                memcpy(&w, rx.payload, sizeof w);
                (void)xQueueSend(window_queue, &w, 0);
            }
        }
        link_rejected = rx.rejected;
        reference_runs += 1;
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(1));
    }
}

/* 100 ms: the detector. Its score is reported and nothing else: it needs verification by a person. */
static void detector_task(void *arg)
{
    static spade_detector_t det;
    TickType_t wake = xTaskGetTickCount();

    (void)arg;
    spade_detect_init(&det);
    for (;;) {
        spade_window_t w;

        while (xQueueReceive(window_queue, &w, 0) == pdTRUE) {
            spade_verdict_t v;

            spade_detect_run(&det, &spade_det_cfg, &spade_dnet, &w, &v);
            detector_score = v.score;
            windows_seen += 1;
        }
        detector_runs += 1;
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(100));
    }
}

static void read_all(void *dst, size_t n)
{
    size_t have = 0;

    while (have < n) {
        int got = uart_read_bytes(HOST_UART, (uint8_t *)dst + have, n - have, portMAX_DELAY);

        if (got > 0)
            have += (size_t)got;
    }
}

static void replay(void)
{
    static spade_ctrl_t ctrl;
    uint32_t n, k;

    read_all(&n, sizeof n);
    uart_write_bytes(HOST_UART, "SPR1", 4);
    uart_write_bytes(HOST_UART, &n, sizeof n);
    spade_ctrl_init(&ctrl, &spade_params);
    for (k = 0; k < n; k++) {
        vector_t v;
        spade_meas_t m;
        spade_out_t o;

        read_all(&v, sizeof v);
        m = (spade_meas_t){v.v[0], v.v[1], v.v[2], v.v[3], v.v[4], v.v[5], v.v[6], v.flags};
        spade_ctrl_step(&ctrl, &m, v.omega_ref, &o);
        uart_write_bytes(HOST_UART, &o, sizeof o);
    }
}

static void replay_windows(void)
{
    static spade_detector_t det;
    uint32_t n, k;

    read_all(&n, sizeof n);
    uart_write_bytes(HOST_UART, "SPX1", 4);
    uart_write_bytes(HOST_UART, &n, sizeof n);
    spade_detect_init(&det);
    for (k = 0; k < n; k++) {
        spade_window_t w;
        spade_verdict_t v;

        read_all(&w, sizeof w);
        spade_detect_run(&det, &spade_det_cfg, &spade_dnet, &w, &v);
        uart_write_bytes(HOST_UART, &v, sizeof v);
    }
}

static void host_task(void *arg)
{
    char tag[4] = {0};

    (void)arg;
    for (;;) {
        memmove(tag, tag + 1, 3);
        read_all(&tag[3], 1);
        if (memcmp(tag, "SPV1", 4) == 0) {
            replay();
        } else if (memcmp(tag, "SPW1", 4) == 0) {
            replay_windows();
        } else if (memcmp(tag, "SPS1", 4) == 0) {
            uint32_t s[7] = {reference_runs, reference_late, detector_runs, windows_seen, link_rejected, SPADE_BUILD_MODE, 0};
            float score = detector_score;

            memcpy(&s[6], &score, sizeof score);
            uart_write_bytes(HOST_UART, "SPT1", 4);
            uart_write_bytes(HOST_UART, s, sizeof s);
        }
    }
}

void app_main(void)
{
    const uart_config_t cfg = {.baud_rate = 115200, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT};

    ESP_ERROR_CHECK(uart_driver_install(HOST_UART, 4096, 4096, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(HOST_UART, &cfg));
    ESP_ERROR_CHECK(uart_driver_install(LINK_UART, 1024, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(LINK_UART, &cfg));
    window_queue = xQueueCreateStatic(2, sizeof(spade_window_t), window_queue_storage, &window_queue_state);
    xTaskCreateStatic(reference_task, "reference", STACK_WORDS, NULL, 10, reference_stack, &reference_tcb);
    xTaskCreateStatic(detector_task, "detector", STACK_WORDS, NULL, 5, detector_stack, &detector_tcb);
    xTaskCreateStatic(host_task, "host", STACK_WORDS, NULL, 2, host_stack, &host_tcb);
}
