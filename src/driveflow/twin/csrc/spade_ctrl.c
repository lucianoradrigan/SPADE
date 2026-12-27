/*
 * spade_ctrl.c - speed PI, MTPA table, current PI with decoupling, optional bounded residual network,
 * circular voltage limit and SVPWM. Same steps, in the same order, as driveflow/twin/control/foc.py.
 */
#include <math.h>
#include "spade_ctrl.h"
#include "spade_nn.h"
#include "spade_safety.h"

#define PI_F 3.14159265358979f
#define TWO_PI_F 6.28318530717959f
#define INV_TWO_PI_F 0.159154943091895f
#define INV_SQRT3_F 0.577350269189626f
#define SQRT3_2_F 0.866025403784439f

/* The C2000 adapter maps this to the TMU (SPADE_SINCOSF defined in its build). */
#ifndef SPADE_SINCOSF
#define SPADE_SINCOSF(x, s, c) \
    do {                       \
        (s) = sinf(x);         \
        (c) = cosf(x);         \
    } while (0)
#endif

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

/* Compensated (Kahan) sum. An integrator adds thousands of increments far smaller than itself, and plain
 * float32 loses their low bits: without this the core drifts from the float64 reference (C1). */
static void accumulate(float *sum, float *rem, float x)
{
    float y = x - *rem;
    float t = *sum + y;

    *rem = (t - *sum) - y;
    *sum = t;
}

/* To [-pi, pi). The arguments stay within a few turns. */
static float wrapf(float x)
{
    float turns = (x + PI_F) * INV_TWO_PI_F;
    int32_t n = (int32_t)turns;

    if ((float)n > turns)
        n -= 1;
    return x - TWO_PI_F * (float)n;
}

void spade_ctrl_init(spade_ctrl_t *c, const spade_params_t *p)
{
    c->p = p;
    c->int_d = c->int_q = c->int_w = 0.0f;
    c->rem_d = c->rem_q = c->rem_w = 0.0f;
    c->i_d_ref = c->i_q_ref = c->torque_ref = c->w_ref = 0.0f;
    c->count = 0;
    c->started = 0;
    c->limited = 0;
    spade_safety_init(&c->safety);
}

/* MTPA currents for a torque: linear interpolation of a uniform table. No iteration. */
static void references(spade_ctrl_t *c, float torque)
{
    const spade_params_t *p = c->p;
    float pos = fabsf(torque) / p->t_max;
    float frac;
    int32_t k;

    if (pos > 1.0f)
        pos = 1.0f;
    pos *= (float)(SPADE_TABLE_POINTS - 1);
    k = (int32_t)pos;
    if (k > SPADE_TABLE_POINTS - 2)
        k = SPADE_TABLE_POINTS - 2;
    frac = pos - (float)k;
    c->i_d_ref = p->table_d[k] + frac * (p->table_d[k + 1] - p->table_d[k]);
    c->i_q_ref = p->table_q[k] + frac * (p->table_q[k + 1] - p->table_q[k]);
    if (torque < 0.0f)
        c->i_q_ref = -c->i_q_ref;
}

/* The torque the bus voltage allows. Only a torque opposed to the speed returns energy to the bus. */
static float braking(const spade_params_t *p, float torque, float omega, float v_dc)
{
    float cap;

    if (v_dc <= p->limits.v_brake_lo || torque * omega >= 0.0f)
        return torque;
    cap = (p->limits.v_brake_hi - v_dc) / (p->limits.v_brake_hi - p->limits.v_brake_lo);
    cap = p->t_max * clampf(cap, 0.0f, 1.0f);
    return clampf(torque, -cap, cap);
}

static void speed_loop(spade_ctrl_t *c, float omega, float omega_ref, float v_dc)
{
    const spade_params_t *p = c->p;
    float e, raw, torque;

    c->w_ref += clampf(omega_ref - c->w_ref, -p->w_ref_step, p->w_ref_step);
    e = c->w_ref - omega;
    raw = p->kp_w * e + c->int_w;
#if SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
    torque = clampf(raw, -p->limits.bringup_t_max, p->limits.bringup_t_max);
#else
    torque = clampf(raw, -p->t_max, p->t_max);
#endif
    if (!(raw != braking(p, torque, omega, v_dc) && raw * e > 0.0f)) { /* clamping anti-windup */
        accumulate(&c->int_w, &c->rem_w, p->ki_w_ts * e);
        if (fabsf(c->int_w) > p->t_max) {
            c->int_w = clampf(c->int_w, -p->t_max, p->t_max);
            c->rem_w = 0.0f;
        }
    }
    c->torque_ref = torque;
    references(c, torque);
}

/* Bounded residual, in units of V_max (decision D8). */
static void residual(const spade_params_t *p, const float *x, float *du_d, float *du_q)
{
    float a[SPADE_NET_MAX_WIDTH], b[SPADE_NET_MAX_WIDTH];
    const float *w = p->net_w, *bias = p->net_b;
    int32_t layer, i, n = SPADE_NET_INPUTS;

    for (i = 0; i < SPADE_NET_INPUTS; i++)
        a[i] = x[i] * p->net_in_scale[i];
    for (layer = 0; layer < p->net_layers; layer++) {
        int32_t units = p->net_width[layer];

        spade_dense(a, n, b, units, w, bias);
        if (layer < p->net_layers - 1)
            spade_relu(b, units, a);
        else
            for (i = 0; i < units; i++)
                a[i] = b[i];
        w += n * units;
        bias += units;
        n = units;
    }
    *du_d = clampf(a[0], -p->net_limit, p->net_limit);
    *du_q = clampf(a[1], -p->net_limit, p->net_limit);
}

static void current_loop(spade_ctrl_t *c, const spade_meas_t *m, spade_out_t *o)
{
    const spade_params_t *p = c->p;
    float i_al = (2.0f * m->i_a - m->i_b - m->i_c) * (1.0f / 3.0f);
    float i_be = (m->i_b - m->i_c) * INV_SQRT3_F;
    float sn, cs, i_d, i_q, omega_e, e_d, e_q, u_d, u_q, v_max, lim_d, lim_q, room;
    float v_al, v_be, v_a, v_b, v_c, hi, lo, zero, inv_vdc;

    SPADE_SINCOSF(m->theta_e, sn, cs);
    i_d = cs * i_al + sn * i_be;
    i_q = cs * i_be - sn * i_al;
    omega_e = p->pole_pairs * m->omega_m;
    e_d = c->i_d_ref - i_d;
    e_q = c->i_q_ref - i_q;
    v_max = m->v_dc * INV_SQRT3_F;
#if SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
    v_max *= p->limits.bringup_v_frac;
#endif
    u_d = p->kp_d * e_d + c->int_d - omega_e * p->l_q * i_q;
    u_q = p->kp_q * e_q + c->int_q + omega_e * (p->l_d * i_d + p->psi_p);
    if (p->net_layers > 0) {
        float x[SPADE_NET_INPUTS], du_d, du_q;

        x[0] = e_d;
        x[1] = e_q;
        x[2] = i_d;
        x[3] = i_q;
        x[4] = omega_e;
        x[5] = m->v_dc;
        residual(p, x, &du_d, &du_q);
        u_d += du_d * v_max;
        u_q += du_q * v_max;
    }
    lim_d = clampf(u_d, -v_max, v_max);
    room = v_max * v_max - lim_d * lim_d;
    room = room > 0.0f ? sqrtf(room) : 0.0f;
    lim_q = clampf(u_q, -room, room);
    accumulate(&c->int_d, &c->rem_d, p->ki_d_ts * (e_d + (lim_d - u_d) / p->kp_d));
    accumulate(&c->int_q, &c->rem_q, p->ki_q_ts * (e_q + (lim_q - u_q) / p->kp_q));

    SPADE_SINCOSF(wrapf(m->theta_e + p->comp_s * omega_e), sn, cs);
    v_al = cs * lim_d - sn * lim_q;
    v_be = sn * lim_d + cs * lim_q;
    v_a = v_al;
    v_b = -0.5f * v_al + SQRT3_2_F * v_be;
    v_c = -0.5f * v_al - SQRT3_2_F * v_be;
    hi = v_a > v_b ? v_a : v_b;
    hi = hi > v_c ? hi : v_c;
    lo = v_a < v_b ? v_a : v_b;
    lo = lo < v_c ? lo : v_c;
    zero = -0.5f * (hi + lo);
    inv_vdc = 1.0f / m->v_dc; /* v_dc is above the undervoltage trip here */
    o->duty_a = clampf(0.5f + (v_a + zero) * inv_vdc, 0.0f, 1.0f);
    o->duty_b = clampf(0.5f + (v_b + zero) * inv_vdc, 0.0f, 1.0f);
    o->duty_c = clampf(0.5f + (v_c + zero) * inv_vdc, 0.0f, 1.0f);
}

static void safe_output(const spade_ctrl_t *c, spade_out_t *o)
{
    /* active short circuit: the three low sides on; coast: the duties do not matter */
    float d = c->p->limits.safe_state_asc != 0 ? 0.0f : 0.5f;

    o->duty_a = o->duty_b = o->duty_c = d;
    o->enable = spade_safety_enable(&c->safety, &c->p->limits);
}

static int32_t begin(spade_ctrl_t *c, const spade_meas_t *m, float *omega_ref, spade_out_t *o)
{
    *omega_ref = spade_safety_step(&c->safety, &c->p->limits, m, *omega_ref);
    if (c->safety.state == SPADE_STATE_TRIPPED) {
        safe_output(c, o);
        return 0;
    }
    if (c->started == 0) { /* bumpless start on a turning motor */
        c->w_ref = m->omega_m;
        c->started = 1;
    }
    return 1;
}

static void finish(spade_ctrl_t *c, const spade_meas_t *m, spade_out_t *o)
{
    c->count += 1;
    if (c->count >= c->p->speed_divider)
        c->count = 0;
    current_loop(c, m, o);
    o->enable = spade_safety_enable(&c->safety, &c->p->limits);
}

void spade_ctrl_step(spade_ctrl_t *c, const spade_meas_t *m, float omega_ref, spade_out_t *o)
{
    if (begin(c, m, &omega_ref, o) == 0)
        return;
    if (c->count == 0)
        speed_loop(c, m->omega_m, omega_ref, m->v_dc);
    if (m->v_dc > c->p->limits.v_brake_lo) { /* every period: the bus is faster than the speed loop */
        references(c, braking(c->p, c->torque_ref, m->omega_m, m->v_dc));
        c->limited = 1;
    } else if (c->limited != 0) {
        references(c, c->torque_ref);
        c->limited = 0;
    }
    finish(c, m, o);
}

void spade_ctrl_step_current(spade_ctrl_t *c, const spade_meas_t *m, float i_d_ref, float i_q_ref, spade_out_t *o)
{
    float omega_ref = m->omega_m;

    if (begin(c, m, &omega_ref, o) == 0)
        return;
    c->i_d_ref = i_d_ref;
    c->i_q_ref = i_q_ref;
    finish(c, m, o);
}

void spade_speed_est_init(spade_speed_est_t *e, float theta_e, float omega_m, const spade_params_t *p)
{
    e->theta = theta_e;
    e->omega_e = omega_m * p->pole_pairs;
}

float spade_speed_est_step(spade_speed_est_t *e, float theta_e, const spade_params_t *p)
{
    float err = wrapf(theta_e - e->theta);

    e->omega_e += p->est_ki_ts * err;
    e->theta = wrapf(e->theta + p->est_kp_ts * err + e->omega_e * p->period_s);
    return e->omega_e / p->pole_pairs;
}
