/*
 * spade_ctrl.h - portable motor controller core of the SPADE motor twin (C99, float32).
 *
 * The same file is compiled for the C2000, the ESP32-S3, the Raspberry Pi and the PC. It holds the
 * control law and the protections; the adapters only do I/O, timing and gate handling.
 *
 * Rules: float and int32_t only (char is 16 bits on the C28x), no malloc, no printf, no recursion, no
 * mutable globals. Peak per-phase amperes and volts, mechanical rad/s, electrical radians.
 *
 * driveflow/twin/control/foc.py is the float64 reference of spade_ctrl_step().
 */
#ifndef SPADE_CTRL_H
#define SPADE_CTRL_H

#include <stdint.h>

#define SPADE_ABI_VERSION 2
#define SPADE_TABLE_POINTS 65
#define SPADE_NET_INPUTS 6
#define SPADE_NET_OUTPUTS 2
#define SPADE_NET_MAX_LAYERS 3
#define SPADE_NET_MAX_WIDTH 12
#define SPADE_NET_MAX_WEIGHTS 100 /* one weight is one MAC: criterion M2 */
#define SPADE_NET_MAX_BIASES 26

/* ---- build mode: DRY_RUN unless the build says otherwise ------------------------------------- */
#define SPADE_MODE_DRY_RUN 0
#define SPADE_MODE_SAFE_BRINGUP 1
#define SPADE_MODE_RUN 2
#ifndef SPADE_BUILD_MODE
#define SPADE_BUILD_MODE SPADE_MODE_DRY_RUN
#endif
#if SPADE_BUILD_MODE == SPADE_MODE_RUN
#error "RUN is not implemented: this firmware has no mode for normal operation of a motor"
#elif SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
#if !defined(SPADE_APPROVED_ARTIFACT) || !defined(SPADE_APPROVED_PROFILE)
#error "SAFE_BRINGUP needs an approval file: build it with driveflow.twin.gate.approval"
#endif
#elif SPADE_BUILD_MODE != SPADE_MODE_DRY_RUN
#error "unknown SPADE_BUILD_MODE"
#endif

/* ---- states and trips ------------------------------------------------------------------------ */
#define SPADE_STATE_DRY_RUN 0
#define SPADE_STATE_ARMED 1
#define SPADE_STATE_SAFE_BRINGUP 2
#define SPADE_STATE_TRIPPED 3

#define SPADE_TRIP_OVERCURRENT 0x0001UL
#define SPADE_TRIP_OVERVOLTAGE 0x0002UL
#define SPADE_TRIP_UNDERVOLTAGE 0x0004UL
#define SPADE_TRIP_OVERSPEED 0x0008UL
#define SPADE_TRIP_OVERTEMP 0x0010UL
#define SPADE_TRIP_NAN 0x0020UL
#define SPADE_TRIP_CURRENT_SUM 0x0040UL
#define SPADE_TRIP_FROZEN_SENSOR 0x0080UL
#define SPADE_TRIP_OPEN_PHASE 0x0100UL
#define SPADE_TRIP_OVERRUN 0x0200UL
#define SPADE_TRIP_WATCHDOG 0x0400UL
#define SPADE_TRIP_LINK 0x0800UL
#define SPADE_TRIP_TIME_LIMIT 0x1000UL /* SAFE_BRINGUP only: 10 s per attempt */

/* spade_meas_t.flags, set by the adapter */
#define SPADE_FLAG_OVERRUN 0x1UL    /* the previous period did not finish in time */
#define SPADE_FLAG_WATCHDOG 0x2UL   /* the watchdog was not serviced */
#define SPADE_FLAG_LINK_USED 0x4UL  /* the speed reference comes from another board (T2, T3) */
#define SPADE_FLAG_LINK_FRESH 0x8UL /* a new reference arrived in this period */
#define SPADE_FLAG_START 0x10UL     /* operator command, only read in the ARMED state */
#define SPADE_FLAG_NO_TEMP 0x20UL   /* there is no temperature channel: temp_c is not read and the overtemperature
                                     * protection is NOT AVAILABLE. An adapter never fills temp_c with a constant */

/* spade_out_t.enable */
#define SPADE_OUT_GATES 0x1UL /* drive the power stage. Never set in a DRY_RUN build */
#define SPADE_OUT_VALID 0x2UL /* no trip: the twin applies these duties */
#define SPADE_OUT_ASC 0x4UL   /* tripped with active short circuit as the safe state */

typedef struct {
    float i_a, i_b, i_c, theta_e, omega_m, v_dc, temp_c;
    uint32_t flags;
} spade_meas_t;

typedef struct {
    float duty_a, duty_b, duty_c;
    uint32_t enable;
} spade_out_t;

typedef struct {
    float i_trip, v_dc_max, v_dc_min, omega_trip, temp_trip, i_sum_trip;
    float omega_ref_max;      /* an upper board can never exceed it */
    float frozen_omega_min;   /* rad/s of reference above which a constant sensor is a fault */
    float open_i_min;         /* A of current modulus needed to judge an open phase */
    float open_ratio;         /* trip when a phase carries less than this share of the modulus */
    float omega_stop;         /* the ramp after a lost link ends below this speed */
    float ramp_step;          /* rad/s per period of that ramp */
    float v_brake_lo, v_brake_hi; /* the braking torque falls linearly to zero between these bus voltages */
    int32_t frozen_periods;
    int32_t link_periods;
    int32_t ramp_periods;     /* that ramp never lasts longer: then the output is cut */
    int32_t safe_state_asc;   /* 0 coast, 1 active short circuit: computed by the gate */
    int32_t bringup_periods;
    float bringup_omega_max, bringup_t_max, bringup_v_frac; /* 10 %: only read by a SAFE_BRINGUP build */
} spade_limits_t;

typedef struct {
    float pole_pairs, l_d, l_q, psi_p;
    float kp_d, kp_q, ki_d_ts, ki_q_ts;
    float kp_w, ki_w_ts, t_max, w_ref_step;
    float comp_s;             /* 1.5 periods, in seconds */
    float est_kp_ts, est_ki_ts, period_s; /* speed observer */
    int32_t speed_divider;
    float table_d[SPADE_TABLE_POINTS];
    float table_q[SPADE_TABLE_POINTS];
    int32_t net_layers;       /* 0: no residual, exactly the FOC */
    int32_t net_width[SPADE_NET_MAX_LAYERS];
    float net_limit;          /* bound of the residual, in units of V_max */
    float net_in_scale[SPADE_NET_INPUTS];
    float net_w[SPADE_NET_MAX_WEIGHTS]; /* row-major (inputs, units), as Keras */
    float net_b[SPADE_NET_MAX_BIASES];
    spade_limits_t limits;
} spade_params_t;

typedef struct {
    int32_t state;
    uint32_t trips;           /* latched until spade_ctrl_init() */
    uint32_t first_trip;
    int32_t frozen_theta, frozen_a, frozen_b, frozen_c;
    float last_theta, last_a, last_b, last_c;
    float open_angle, open_skipped, open_sum_a, open_sum_b, open_sum_c;
    int32_t link_age;
    int32_t link_lost;
    float link_ref;
    int32_t ramp_count;
    int32_t bringup_count;
    int32_t started;
} spade_safety_t;

typedef struct {
    float theta, omega_e;
} spade_speed_est_t;

typedef struct {
    const spade_params_t *p;
    float int_d, int_q, int_w;
    float rem_d, rem_q, rem_w; /* what float32 dropped from each integrator (compensated sum) */
    float i_d_ref, i_q_ref, torque_ref, w_ref;
    int32_t count;
    int32_t started;
    int32_t limited;          /* the bus voltage is limiting the braking torque */
    spade_safety_t safety;
} spade_ctrl_t;

void spade_ctrl_init(spade_ctrl_t *c, const spade_params_t *p);
void spade_ctrl_step(spade_ctrl_t *c, const spade_meas_t *m, float omega_ref, spade_out_t *o);

/* Current-reference variant: the speed loop is replaced by the given references (criterion R1). */
void spade_ctrl_step_current(spade_ctrl_t *c, const spade_meas_t *m, float i_d_ref, float i_q_ref, spade_out_t *o);

/* Tracking observer: mechanical speed from the measured electrical angle. For the adapters. */
void spade_speed_est_init(spade_speed_est_t *e, float theta_e, float omega_m, const spade_params_t *p);
float spade_speed_est_step(spade_speed_est_t *e, float theta_e, const spade_params_t *p);

#endif
