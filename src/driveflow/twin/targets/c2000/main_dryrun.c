/*
 * main_dryrun.c - LAUNCHXL-F28379D: the complete control interrupt at 10 kHz with the power stage DISABLED.
 *
 * NOT EXECUTED ON THE BOARD. Three independent barriers keep the gates off:
 *   1. the PWM pins are never connected to the ePWM: they stay as inputs (high impedance);
 *   2. a one-shot trip is forced on the three ePWM before the counters start and is never cleared;
 *   3. the core is a DRY_RUN build: it never sets SPADE_OUT_GATES.
 * There is no code here that undoes any of the three.
 *
 * The hardware overcurrent trip (comparators to the trip zone, works with the CPU stopped) is configured.
 */
#include <math.h>
#include "board.h"
#include "board_map.h"
#include "spade_detect.h"
#include "spade_link.h"
#include "spade_params.h"

#if SPADE_BUILD_MODE != SPADE_MODE_DRY_RUN
#error "main_dryrun.c is only for DRY_RUN builds"
#endif

#define PWM_PERIOD_TICKS 5000U /* up-down count at EPWMCLK = 100 MHz: 10 kHz */
#define TWO_PI_F 6.28318530717959f

static const uint32_t pwm_base[3] = {EPWM1_BASE, EPWM2_BASE, EPWM3_BASE};
static const uint32_t cmpss_base[3] = {CMPSS1_BASE, CMPSS2_BASE, CMPSS3_BASE};

static spade_ctrl_t ctrl;
static spade_resid_t resid;
static spade_speed_est_t speed;
static volatile spade_out_t last_out;
static volatile uint32_t isr_count, overruns, worst_cycles;
static volatile int32_t window_ready;
static spade_window_t window;
static int32_t speed_started;
static volatile float omega_ref = 0.0f; /* a DRY_RUN build is not asked to turn anything */

static void pwm_init(void)
{
    int16_t i;

    SysCtl_disablePeripheral(SYSCTL_PERIPH_CLK_TBCLKSYNC);
    for (i = 0; i < 3; i++) {
        uint32_t b = pwm_base[i];

        /* barrier 2 goes first, before anything can count */
        EPWM_setTripZoneAction(b, EPWM_TZ_ACTION_EVENT_TZA, EPWM_TZ_ACTION_LOW);
        EPWM_setTripZoneAction(b, EPWM_TZ_ACTION_EVENT_TZB, EPWM_TZ_ACTION_LOW);
        EPWM_forceTripZoneEvent(b, EPWM_TZ_FORCE_EVENT_OST);

        EPWM_setClockPrescaler(b, EPWM_CLOCK_DIVIDER_1, EPWM_HSCLOCK_DIVIDER_1);
        EPWM_setTimeBasePeriod(b, PWM_PERIOD_TICKS);
        EPWM_setTimeBaseCounter(b, 0U);
        EPWM_disablePhaseShiftLoad(b);
        EPWM_setTimeBaseCounterMode(b, EPWM_COUNTER_MODE_UP_DOWN);
        EPWM_setCounterCompareShadowLoadMode(b, EPWM_COUNTER_COMPARE_A, EPWM_COMP_LOAD_ON_CNTR_ZERO);
        EPWM_setCounterCompareValue(b, EPWM_COUNTER_COMPARE_A, PWM_PERIOD_TICKS / 2U);
        EPWM_setActionQualifierAction(b, EPWM_AQ_OUTPUT_A, EPWM_AQ_OUTPUT_HIGH, EPWM_AQ_OUTPUT_ON_TIMEBASE_UP_CMPA);
        EPWM_setActionQualifierAction(b, EPWM_AQ_OUTPUT_A, EPWM_AQ_OUTPUT_LOW, EPWM_AQ_OUTPUT_ON_TIMEBASE_DOWN_CMPA);
        EPWM_setDeadBandDelayPolarity(b, EPWM_DB_RED, EPWM_DB_POLARITY_ACTIVE_HIGH);
        EPWM_setDeadBandDelayPolarity(b, EPWM_DB_FED, EPWM_DB_POLARITY_ACTIVE_LOW);
        EPWM_setDeadBandDelayMode(b, EPWM_DB_RED, true);
        EPWM_setDeadBandDelayMode(b, EPWM_DB_FED, true);
        EPWM_setRisingEdgeDelayCount(b, MAP_DEAD_TIME_TICKS);
        EPWM_setFallingEdgeDelayCount(b, MAP_DEAD_TIME_TICKS);

        /* hardware overcurrent: TRIP4 -> digital compare A event 1 -> one-shot trip, asynchronous */
        EPWM_selectDigitalCompareTripInput(b, EPWM_DC_TRIP_TRIPIN4, EPWM_DC_TYPE_DCAH);
        EPWM_setTripZoneDigitalCompareEventCondition(b, EPWM_TZ_DC_OUTPUT_A1, EPWM_TZ_EVENT_DCXH_HIGH);
        EPWM_setDigitalCompareEventSource(b, EPWM_DC_MODULE_A, EPWM_DC_EVENT_1, EPWM_DC_EVENT_SOURCE_ORIG_SIGNAL);
        EPWM_setDigitalCompareEventSyncMode(b, EPWM_DC_MODULE_A, EPWM_DC_EVENT_1, EPWM_DC_EVENT_INPUT_NOT_SYNCED);
        EPWM_enableTripZoneSignals(b, EPWM_TZ_SIGNAL_DCAEVT1);
    }
    EPWM_setADCTriggerSource(EPWM1_BASE, EPWM_SOC_A, EPWM_SOC_TBCTR_ZERO);
    EPWM_setADCTriggerEventPrescale(EPWM1_BASE, EPWM_SOC_A, 1U);
    EPWM_enableADCTrigger(EPWM1_BASE, EPWM_SOC_A);
}

/* Window comparators at the software overcurrent limit of the artifact, both signs. */
static void overcurrent_init(void)
{
    float codes = spade_params.limits.i_trip / MAP_AMPS_PER_CODE;
    uint16_t high = (uint16_t)(MAP_AMPS_ZERO_CODE + codes), low = (uint16_t)(MAP_AMPS_ZERO_CODE - codes);
    int16_t i;

    for (i = 0; i < 3; i++) {
        uint32_t b = cmpss_base[i];

        CMPSS_enableModule(b);
        CMPSS_configDAC(b, CMPSS_DACREF_VDDA | CMPSS_DACVAL_SYSCLK | CMPSS_DACSRC_SHDW);
        CMPSS_setDACValueHigh(b, high);
        CMPSS_setDACValueLow(b, low);
        CMPSS_configHighComparator(b, CMPSS_INSRC_DAC);
        CMPSS_configLowComparator(b, CMPSS_INSRC_DAC | CMPSS_INV_INVERTED);
        CMPSS_configOutputsHigh(b, CMPSS_TRIPOUT_ASYNC_COMP | CMPSS_TRIP_ASYNC_COMP);
        CMPSS_configOutputsLow(b, CMPSS_TRIPOUT_ASYNC_COMP | CMPSS_TRIP_ASYNC_COMP);
    }
    XBAR_setEPWMMuxConfig(XBAR_TRIP4, XBAR_EPWM_MUX00_CMPSS1_CTRIPH_OR_L);
    XBAR_setEPWMMuxConfig(XBAR_TRIP4, XBAR_EPWM_MUX02_CMPSS2_CTRIPH_OR_L);
    XBAR_setEPWMMuxConfig(XBAR_TRIP4, XBAR_EPWM_MUX04_CMPSS3_CTRIPH_OR_L);
    XBAR_enableEPWMMux(XBAR_TRIP4, XBAR_MUX00 | XBAR_MUX02 | XBAR_MUX04);
}

static void adc_init(void)
{
    static const uint32_t base[3] = {ADCA_BASE, ADCB_BASE, ADCC_BASE};
    int16_t i;

    for (i = 0; i < 3; i++) {
        ADC_setPrescaler(base[i], ADC_CLK_DIV_4_0);
        ADC_setMode(base[i], ADC_RESOLUTION_12BIT, ADC_MODE_SINGLE_ENDED);
        ADC_setInterruptPulseMode(base[i], ADC_PULSE_END_OF_CONV);
        ADC_enableConverter(base[i]);
    }
    DEVICE_DELAY_US(1000);
    ADC_setupSOC(ADCA_BASE, ADC_SOC_NUMBER0, ADC_TRIGGER_EPWM1_SOCA, MAP_IA_CHANNEL, 15U);
    ADC_setupSOC(ADCB_BASE, ADC_SOC_NUMBER0, ADC_TRIGGER_EPWM1_SOCA, MAP_IB_CHANNEL, 15U);
    ADC_setupSOC(ADCC_BASE, ADC_SOC_NUMBER0, ADC_TRIGGER_EPWM1_SOCA, MAP_IC_CHANNEL, 15U);
    ADC_setupSOC(ADCA_BASE, ADC_SOC_NUMBER1, ADC_TRIGGER_EPWM1_SOCA, MAP_VDC_CHANNEL, 15U);
    ADC_setupSOC(ADCB_BASE, ADC_SOC_NUMBER1, ADC_TRIGGER_EPWM1_SOCA, MAP_TEMP_CHANNEL, 15U);
    ADC_setInterruptSource(ADCA_BASE, ADC_INT_NUMBER1, ADC_SOC_NUMBER1);
    ADC_enableInterrupt(ADCA_BASE, ADC_INT_NUMBER1);
    ADC_clearInterruptStatus(ADCA_BASE, ADC_INT_NUMBER1);
}

static void encoder_init(void)
{
    GPIO_setPinConfig(GPIO_20_EQEP1A);
    GPIO_setPinConfig(GPIO_21_EQEP1B);
    EQEP_setDecoderConfig(EQEP1_BASE, EQEP_CONFIG_2X_RESOLUTION | EQEP_CONFIG_QUADRATURE | EQEP_CONFIG_NO_SWAP);
    EQEP_setPositionCounterConfig(EQEP1_BASE, EQEP_POSITION_RESET_MAX_POS, MAP_ENCODER_COUNTS - 1UL);
    EQEP_enableModule(EQEP1_BASE);
}

static float electrical_angle(void)
{
    float turns = (float)EQEP_getPosition(EQEP1_BASE) * spade_params.pole_pairs / (float)MAP_ENCODER_COUNTS;

    turns -= (float)(int32_t)turns;
    turns = turns * TWO_PI_F + MAP_THETA_OFFSET_RAD;
    return turns >= 0.5f * TWO_PI_F ? turns - TWO_PI_F : turns;
}

__interrupt void control_isr(void)
{
    uint32_t t0 = CPUTimer_getTimerCount(CPUTIMER1_BASE), cycles;
    spade_meas_t m;
    spade_out_t o;
    spade_window_t w;
    float u_al, u_be, duty[3];
    int16_t i;

    m.i_a = ((float)ADC_readResult(ADCARESULT_BASE, ADC_SOC_NUMBER0) - MAP_AMPS_ZERO_CODE) * MAP_AMPS_PER_CODE;
    m.i_b = ((float)ADC_readResult(ADCBRESULT_BASE, ADC_SOC_NUMBER0) - MAP_AMPS_ZERO_CODE) * MAP_AMPS_PER_CODE;
    m.i_c = ((float)ADC_readResult(ADCCRESULT_BASE, ADC_SOC_NUMBER0) - MAP_AMPS_ZERO_CODE) * MAP_AMPS_PER_CODE;
    m.v_dc = (float)ADC_readResult(ADCARESULT_BASE, ADC_SOC_NUMBER1) * MAP_VOLTS_PER_CODE;
    m.theta_e = electrical_angle();
    if (speed_started == 0) {
        spade_speed_est_init(&speed, m.theta_e, 0.0f, &spade_params);
        speed_started = 1;
    }
    m.omega_m = spade_speed_est_step(&speed, m.theta_e, &spade_params);
    m.flags = 0UL;
#if MAP_TEMP_PRESENT
    m.temp_c = (float)ADC_readResult(ADCBRESULT_BASE, ADC_SOC_NUMBER1) * MAP_DEGC_PER_CODE;
#else
    m.temp_c = NAN; /* an unconnected pin would look like a healthy reading */
    m.flags |= SPADE_FLAG_NO_TEMP;
#endif
    if (ADC_getInterruptOverflowStatus(ADCA_BASE, ADC_INT_NUMBER1)) { /* the previous period did not end in time */
        m.flags |= SPADE_FLAG_OVERRUN;
        overruns += 1UL;
        ADC_clearInterruptOverflowStatus(ADCA_BASE, ADC_INT_NUMBER1);
    }

    spade_ctrl_step(&ctrl, &m, omega_ref, &o);
    spade_duty_to_ab(&o, m.v_dc, &u_al, &u_be);
    if (spade_resid_step(&resid, &spade_det_cfg, &m, u_al, u_be, omega_ref, ctrl.i_d_ref, ctrl.i_q_ref, &w) != 0 && window_ready == 0) {
        window = w;
        window_ready = 1;
    }
    duty[0] = o.duty_a;
    duty[1] = o.duty_b;
    duty[2] = o.duty_c;
    for (i = 0; i < 3; i++) /* compare registers only: the outputs stay tripped and unconnected */
        EPWM_setCounterCompareValue(pwm_base[i], EPWM_COUNTER_COMPARE_A, (uint16_t)((1.0f - duty[i]) * (float)PWM_PERIOD_TICKS));
    last_out = o;
    isr_count += 1UL;

    ADC_clearInterruptStatus(ADCA_BASE, ADC_INT_NUMBER1);
    Interrupt_clearACKGroup(INTERRUPT_ACK_GROUP1);
    cycles = t0 - CPUTimer_getTimerCount(CPUTIMER1_BASE);
    if (cycles > worst_cycles)
        worst_cycles = cycles;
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

    spade_ctrl_init(&ctrl, &spade_params);
    spade_resid_init(&resid);
    encoder_init();
    adc_init();
    overcurrent_init();
    pwm_init();
    Interrupt_register(INT_ADCA1, &control_isr);
    Interrupt_enable(INT_ADCA1);
    SysCtl_setWatchdogMode(SYSCTL_WD_MODE_RESET);
    SysCtl_serviceWatchdog();
    SysCtl_enableWatchdog();
    EINT;
    ERTM;
    SysCtl_enablePeripheral(SYSCTL_PERIPH_CLK_TBCLKSYNC);

    for (;;) {
        static uint32_t seen = 0UL;

        if (isr_count != seen) { /* the watchdog is only serviced while the control interrupt is alive */
            seen = isr_count;
            SysCtl_serviceWatchdog();
        }
        if (window_ready != 0) { /* once every 100 ms */
            uint32_t rms_ma = (uint32_t)(1000.0f * window.rms[1]);

            window_ready = 0;
            sci_puts("\nDRY_RUN gates=off residual_q_ma=");
            sci_putu(rms_ma);
            sci_puts(" tripzone=");
            sci_putu((EPWM_getTripZoneFlagStatus(EPWM1_BASE) & EPWM_TZ_FLAG_OST) != 0U ? 1UL : 0UL);
            sci_puts(" state=");
            sci_putu((uint32_t)ctrl.safety.state);
            sci_puts(" trips=");
            sci_putu(ctrl.safety.trips);
            sci_puts(" worst_cycles=");
            sci_putu(worst_cycles);
            sci_puts(" overruns=");
            sci_putu(overruns);
#if !MAP_TEMP_PRESENT
            sci_puts(" overtemperature=protection_not_available");
#endif
        }
    }
}
