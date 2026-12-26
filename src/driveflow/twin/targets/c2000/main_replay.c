/*
 * main_replay.c - LAUNCHXL-F28379D: replays simulated control periods from flash and measures the cycles of
 * each step with CPU timer 1. It uses the blue LED and SCI-A (115200 8N1) only: no PWM, no ADC, no motor.
 * The report repeats every two seconds, so a monitor can attach at any moment.
 */
#include <math.h>
#include "board.h"
#include "spade_detect.h"
#include "spade_params.h"
#include "test_vectors.h"

static spade_ctrl_t ctrl;
static spade_resid_t resid;

static uint32_t float_bits(float f)
{
    union { float f; uint32_t u; } v;

    v.f = f;
    return v.u;
}

static void kv(const char *key, uint32_t value)
{
    sci_puts(key);
    sci_putu(value);
}

static uint32_t now(void)
{
    return CPUTimer_getTimerCount(CPUTIMER1_BASE);
}

void main(void)
{
    board_init();
    sci_init(115200);
    CPUTimer_stopTimer(CPUTIMER1_BASE);
    CPUTimer_setPeriod(CPUTIMER1_BASE, 0xFFFFFFFFUL);
    CPUTimer_setPreScaler(CPUTIMER1_BASE, 0U);
    CPUTimer_reloadTimerCounter(CPUTIMER1_BASE);
    CPUTimer_startTimer(CPUTIMER1_BASE);

    for (;;) {
        uint32_t t0, overhead, worst = 0UL, worst_at = 0UL, best = 0xFFFFFFFFUL, resid_worst = 0UL, wrong = 0UL;
        uint64_t total = 0ULL;
        float err = 0.0f;
        int32_t k;

        t0 = now();
        overhead = t0 - now();
        spade_ctrl_init(&ctrl, &spade_params);
        spade_resid_init(&resid);
        for (k = 0; k < SPADE_TEST_STEPS; k++) {
            const spade_out_t *e = &spade_test_expected[k];
            spade_window_t w;
            spade_out_t o;
            uint32_t cycles;
            float u_al, u_be, d;

            t0 = now();
            spade_ctrl_step(&ctrl, &spade_test_meas[k], spade_test_ref[k], &o);
            cycles = t0 - now() - overhead;
            total += cycles;
            if (cycles > worst) {
                worst = cycles;
                worst_at = (uint32_t)k;
            }
            if (cycles < best)
                best = cycles;
            t0 = now();
            spade_duty_to_ab(&o, spade_test_meas[k].v_dc, &u_al, &u_be);
            (void)spade_resid_step(&resid, &spade_det_cfg, &spade_test_meas[k], u_al, u_be, spade_test_ref[k], ctrl.i_d_ref, ctrl.i_q_ref, &w);
            cycles = t0 - now() - overhead;
            if (cycles > resid_worst)
                resid_worst = cycles;
            d = fabsf(o.duty_a - e->duty_a);
            err = d > err ? d : err;
            d = fabsf(o.duty_b - e->duty_b);
            err = d > err ? d : err;
            d = fabsf(o.duty_c - e->duty_c);
            err = d > err ? d : err;
            if (o.enable != e->enable)
                wrong += 1UL;
        }
        sci_puts("\nSPADE-TWIN-BEGIN artifact=" SPADE_ARTIFACT_ID);
        kv(" steps=", (uint32_t)SPADE_TEST_STEPS);
        kv(" sysclk=", DEVICE_SYSCLK_FREQ);
        kv(" mode=", (uint32_t)SPADE_BUILD_MODE);
        kv("\nCTRL max_cycles=", worst);
        kv(" at=", worst_at);
        kv(" min_cycles=", best);
        kv(" mean_cycles=", (uint32_t)(total / (uint64_t)SPADE_TEST_STEPS));
        kv("\nRESIDUAL max_cycles=", resid_worst);
        kv("\nPARITY max_duty_err_bits=", float_bits(err));
        kv(" enable_mismatches=", wrong);
        sci_puts("\nSPADE-TWIN-END\n");
        GPIO_togglePin(DEVICE_GPIO_PIN_LED1);
        DEVICE_DELAY_US(2000000);
    }
}
