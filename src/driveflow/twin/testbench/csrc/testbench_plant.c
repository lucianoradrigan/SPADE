/* testbench_plant.c - same steps, in the same order, as TwinPlant._advance and TwinPlant._output. */
#include "testbench_plant.h"

#define SUBSTEPS 4
#define DEAD_TIME_FADE_A 2.0
#define OPEN_PHASE_FORCE_S 0.02
#define METER_FILTER_S 0.1 /* of the torque meter's display */
#define EPS_T 1e-12

typedef struct { double d, q, w, t; } vec_t;

/* ------------------------------------------------------------------------------------ random numbers */
static uint64_t next(uint64_t *s) /* splitmix64 */
{
    uint64_t z = (*s += 0x9E3779B97F4A7C15ULL);

    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

double tb_uniform(uint64_t *rng)
{
    return (double)(next(rng) >> 11) * (1.0 / 9007199254740992.0);
}

/* Sum of 12 uniforms of 16 bits, minus 6: mean 0, variance 1, never beyond 6. */
static double gauss(uint64_t *rng)
{
    double sum = 0.0;
    int32_t i, k;

    for (i = 0; i < 3; i++) {
        uint64_t v = next(rng);

        for (k = 0; k < 4; k++)
            sum += (double)((v >> (16 * k)) & 0xFFFFULL) + 0.5;
    }
    return sum * (1.0 / 65536.0) - 6.0;
}

/* ------------------------------------------------------------------------------------ small pieces */
static double quantize(double x, double step)
{
    return step > 0.0 ? tb_rint(x / step) * step : x;
}

static void to_abc(double a, double b, double *i)
{
    i[0] = a;
    i[1] = -0.5 * a + TB_SQRT3_2 * b;
    i[2] = -0.5 * a - TB_SQRT3_2 * b;
}

static void to_ab(const double *v, double *a, double *b)
{
    *a = (2.0 * v[0] - v[1] - v[2]) / 3.0;
    *b = (v[1] - v[2]) / (2.0 * TB_SQRT3_2);
}

static double sign(double x)
{
    return tb_fabs(x) > 1e-9 ? (x > 0.0 ? 1.0 : -1.0) : 0.0;
}

static int32_t fault_on(const tb_plant_t *s, int32_t kind, double t)
{
    return s->fault == kind && t >= s->fault_time - EPS_T;
}

static double ageing(const tb_plant_cfg_t *c, int32_t kind, double t)
{
    return c->age_kind == kind && c->age_seconds > 0.0 ? c->age_final * tb_clip(t / c->age_seconds, 0.0, 1.0) : 0.0;
}

static double load_torque(const tb_plant_cfg_t *c, const tb_plant_t *s)
{
    double w = s->omega, side = tb_clip(w / c->load_smooth, -1.0, 1.0);

    switch (s->load_type) {
    case TB_LOAD_OPPOSING:
        return s->load_cmd * side;
    case TB_LOAD_QUADRATIC:
        return s->load_cmd * w * tb_fabs(w) / (c->load_base * c->load_base);
    case TB_LOAD_TABLE: {
        double pos = tb_clip(tb_fabs(w) / c->table_w_max, 0.0, 1.0) * (double)(TB_TABLE_POINTS - 1);
        int32_t k = (int32_t)pos;

        if (k > TB_TABLE_POINTS - 2)
            k = TB_TABLE_POINTS - 2;
        return s->load_cmd * side * (c->table[k] + (pos - (double)k) * (c->table[k + 1] - c->table[k]));
    }
    default:
        return s->load_cmd;
    }
}

/* ------------------------------------------------------------------------------------ motor, rotor frame */
typedef struct { double ld, lq, j; } inverse_t; /* divisions are slow, and these do not change within a period */

static inline vec_t rate(const tb_plant_cfg_t *c, const tb_plant_t *s, const inverse_t *inv, vec_t x, double ua, double ub)
{
    double sn, cs, ud, uq, we = c->pole_pairs * x.w, torque, net;
    vec_t r;

    tb_sincos(x.t, &sn, &cs);
    ud = cs * ua + sn * ub;
    uq = cs * ub - sn * ua;
    r.d = (ud - s->r_s * x.d + we * c->l_q * x.q) * inv->ld;
    r.q = (uq - s->r_s * x.q - we * (c->l_d * x.d + s->psi)) * inv->lq;
    torque = 1.5 * c->pole_pairs * (s->psi + (c->l_d - c->l_q) * x.d) * x.q;
    net = torque - c->b * x.w - s->load;
    if (s->ripple_nm != 0.0) {
        tb_sincos(x.t / c->pole_pairs + c->ripple_phase, &sn, &cs);
        net += s->ripple_nm * sn;
    }
    r.w = net * inv->j;
    r.t = we;
    return r;
}

static inline vec_t axpy(vec_t a, double h, vec_t b)
{
    a.d += h * b.d;
    a.q += h * b.q;
    a.w += h * b.w;
    a.t += h * b.t;
    return a;
}

static vec_t rk4(const tb_plant_cfg_t *c, const tb_plant_t *s, vec_t x, double ua, double ub)
{
    const inverse_t inv = {1.0 / c->l_d, 1.0 / c->l_q, 1.0 / c->j};
    double h = c->dt / SUBSTEPS, g = h / 6.0;
    int32_t n;

    for (n = 0; n < SUBSTEPS; n++) {
        vec_t k1 = rate(c, s, &inv, x, ua, ub);
        vec_t k2 = rate(c, s, &inv, axpy(x, 0.5 * h, k1), ua, ub);
        vec_t k3 = rate(c, s, &inv, axpy(x, 0.5 * h, k2), ua, ub);
        vec_t k4 = rate(c, s, &inv, axpy(x, h, k3), ua, ub);

        x.d += g * (k1.d + 2.0 * k2.d + 2.0 * k3.d + k4.d);
        x.q += g * (k1.q + 2.0 * k2.q + 2.0 * k3.q + k4.q);
        x.w += g * (k1.w + 2.0 * k2.w + 2.0 * k3.w + k4.w);
        x.t += g * (k1.t + 2.0 * k2.t + 2.0 * k3.t + k4.t);
    }
    return x;
}

/* ------------------------------------------------------------------------------------ motor, phase windings */
/* The model of pmsm_abc.py for an open phase and for unequal resistances. Its projections W'L(theta)W are written out: in
 * the stator frame they are 1.5 [L0 + L1 cos 2t, L1 sin 2t; L1 sin 2t, L0 - L1 cos 2t]. With a phase open the current
 * has one unknown, along G[phase]. Here d and q of vec_t hold i_alpha and i_beta, or the one unknown in d. */
static const double G[3][2] = {{0.0, 2.0 / TB_SQRT3}, {1.0, 1.0 / TB_SQRT3}, {1.0, -1.0 / TB_SQRT3}};

static vec_t phase_rate(const tb_plant_cfg_t *c, const tb_plant_t *s, vec_t x, double ua, double ub, const double *r_abc, int32_t open)
{
    double l0 = 0.5 * (c->l_d + c->l_q), l1 = 0.5 * (c->l_d - c->l_q), we = c->pole_pairs * x.w;
    double sn, cs, s2, c2, ia, ib, i[3], v[3], ra, rb, da, db, ba, bb, maa, mab, mbb, torque;
    vec_t r;
    int32_t k;

    tb_sincos(x.t, &sn, &cs);
    s2 = 2.0 * sn * cs;
    c2 = cs * cs - sn * sn;
    ia = open < 0 ? x.d : G[open][0] * x.d;
    ib = open < 0 ? x.q : G[open][1] * x.d;
    to_abc(ia, ib, i);
    for (k = 0; k < 3; k++)
        v[k] = r_abc[k] * i[k];
    ra = 1.5 * ((2.0 * v[0] - v[1] - v[2]) / 3.0);
    rb = 1.5 * ((v[1] - v[2]) / TB_SQRT3);
    da = 3.0 * l1 * (-s2 * ia + c2 * ib); /* dL/dtheta i */
    db = 3.0 * l1 * (c2 * ia + s2 * ib);
    ba = 1.5 * ua - ra - we * (da - 1.5 * s->psi * sn);
    bb = 1.5 * ub - rb - we * (db + 1.5 * s->psi * cs);
    maa = 1.5 * (l0 + l1 * c2);
    mab = 1.5 * l1 * s2;
    mbb = 1.5 * (l0 - l1 * c2);
    if (open < 0) {
        double det = maa * mbb - mab * mab;

        r.d = (mbb * ba - mab * bb) / det;
        r.q = (maa * bb - mab * ba) / det;
    } else {
        double g0 = G[open][0], g1 = G[open][1];

        r.d = (g0 * ba + g1 * bb) / (g0 * g0 * maa + 2.0 * g0 * g1 * mab + g1 * g1 * mbb);
        r.q = 0.0;
    }
    torque = c->pole_pairs * (0.5 * (ia * da + ib * db) + 1.5 * s->psi * (cs * ib - sn * ia));
    if (s->ripple_nm != 0.0) {
        tb_sincos(x.t / c->pole_pairs + c->ripple_phase, &sn, &cs);
        torque += s->ripple_nm * sn;
    }
    r.w = (torque - c->b * x.w - s->load) / c->j;
    r.t = we;
    return r;
}

static vec_t phase_step(const tb_plant_cfg_t *c, const tb_plant_t *s, vec_t x0, double ua, double ub, const double *r_abc, int32_t open)
{
    double sn, cs, a, b, i[3], h = c->dt / SUBSTEPS, g = h / 6.0;
    vec_t x = x0;
    int32_t n;

    tb_sincos(x0.t, &sn, &cs);
    a = cs * x0.d - sn * x0.q;
    b = sn * x0.d + cs * x0.q;
    to_abc(a, b, i);
    if (open < 0) {
        x.d = a;
        x.q = b;
    } else {
        x.d = 0.5 * (open == 0 ? i[1] - i[2] : (open == 1 ? i[0] - i[2] : i[0] - i[1]));
        x.q = 0.0;
    }
    for (n = 0; n < SUBSTEPS; n++) {
        vec_t k1 = phase_rate(c, s, x, ua, ub, r_abc, open);
        vec_t k2 = phase_rate(c, s, axpy(x, 0.5 * h, k1), ua, ub, r_abc, open);
        vec_t k3 = phase_rate(c, s, axpy(x, 0.5 * h, k2), ua, ub, r_abc, open);
        vec_t k4 = phase_rate(c, s, axpy(x, h, k3), ua, ub, r_abc, open);

        x.d += g * (k1.d + 2.0 * k2.d + 2.0 * k3.d + k4.d);
        x.q += g * (k1.q + 2.0 * k2.q + 2.0 * k3.q + k4.q);
        x.w += g * (k1.w + 2.0 * k2.w + 2.0 * k3.w + k4.w);
        x.t += g * (k1.t + 2.0 * k2.t + 2.0 * k3.t + k4.t);
    }
    a = open < 0 ? x.d : G[open][0] * x.d;
    b = open < 0 ? x.q : G[open][1] * x.d;
    tb_sincos(x.t, &sn, &cs);
    x.d = cs * a + sn * b;
    x.q = cs * b - sn * a;
    return x;
}

/* ------------------------------------------------------------------------------------ temperature */
static void apply_temperature(const tb_plant_cfg_t *c, tb_plant_t *s, double t)
{
    double demag = fault_on(s, TB_FAULT_DEMAGNETIZATION, t) ? s->fault_severity : 1.0;

    s->r_s = c->r_s * (1.0 + c->alpha_copper * (s->t_w - c->temp_reference));
    s->psi = c->psi * (1.0 + c->alpha_magnet * (s->t_h - c->temp_reference)) * demag * (1.0 - ageing(c, TB_AGE_MAGNET, t));
}

void tb_plant_temperatures(const tb_plant_cfg_t *c, tb_plant_t *s, double loss_w)
{
    double w = s->t_w - c->ambient, h = s->t_h - c->ambient;

    s->t_w = c->ambient + c->ad00 * w + c->ad01 * h + c->bd0 * loss_w;
    s->t_h = c->ambient + c->ad10 * w + c->ad11 * h + c->bd1 * loss_w;
}

/* ------------------------------------------------------------------------------------ sensors */
static void sense(const tb_plant_cfg_t *c, tb_plant_t *s, double t, int32_t first)
{
    double sn, cs, i[3], theta, off[3], gain[3];
    double *out[3];
    int32_t k;

    tb_sincos(s->theta, &sn, &cs);
    to_abc(cs * s->i_d - sn * s->i_q, sn * s->i_d + cs * s->i_q, i);
    s->i_a = i[0];
    s->i_b = i[1];
    s->i_c = i[2];
    off[0] = c->off_a; off[1] = c->off_b; off[2] = c->off_c;
    gain[0] = 1.0 + c->gain_a; gain[1] = 1.0 + c->gain_b; gain[2] = 1.0 + c->gain_c;
    if (fault_on(s, TB_FAULT_GAIN, t))
        gain[s->fault_phase] += s->fault_severity;
    if (fault_on(s, TB_FAULT_OFFSET, t))
        off[s->fault_phase] += s->fault_severity * c->i_full_scale;
    if (c->age_kind == TB_AGE_OFFSET)
        off[c->age_phase] += ageing(c, TB_AGE_OFFSET, t) * c->i_full_scale;
    out[0] = &s->meas_i_a; out[1] = &s->meas_i_b; out[2] = &s->meas_i_c;
    for (k = 0; k < 3; k++) {
        double v = i[k] * gain[k] + off[k];

        if (c->noise != 0)
            v += c->noise_a * gauss(&s->rng);
        *out[k] = tb_clip(quantize(v, c->i_step), -c->i_full_scale, c->i_full_scale - c->i_step);
    }
    s->meas_v_dc = quantize(s->v_dc, c->v_step);
    s->meas_temp = quantize(s->t_w, c->temp_step);
    theta = s->theta;
    if (fault_on(s, TB_FAULT_ENCODER, t))
        theta += s->fault_severity * (TB_PI / 180.0);
    theta = tb_wrap(quantize(theta + c->enc_offset, c->enc_step));
    s->meas_theta = theta;
    if (first != 0) {
        s->theta_hat = theta;
        s->omega_hat = s->omega * c->pole_pairs;
    } else {
        double e = tb_wrap(theta - s->theta_hat);

        s->omega_hat += c->est_ki * e;
        s->theta_hat = tb_wrap(s->theta_hat + c->est_kp * e + s->omega_hat * c->dt);
    }
    s->meas_omega = s->omega_hat / c->pole_pairs;
}

/* ------------------------------------------------------------------------------------ interface */
void tb_plant_init(const tb_plant_cfg_t *c, tb_plant_t *s, uint64_t seed)
{
    unsigned char *p = (unsigned char *)s;
    uint32_t i;

    for (i = 0; i < sizeof *s; i++)
        p[i] = 0;
    s->omega = c->omega0;
    s->theta = tb_wrap(c->theta0);
    s->v_dc = s->v_floor = c->v_source;
    s->t_w = s->t_h = s->t_res = c->ambient;
    s->pend_a = s->pend_b = s->pend_c = 0.5;
    s->gates = 1;
    s->resistor_enabled = c->resistor;
    s->rng = seed;
    apply_temperature(c, s, 0.0);
    sense(c, s, 0.0, 1);
}

void tb_plant_fault(tb_plant_t *s, double t, int32_t kind, double severity, int32_t phase)
{
    s->fault = kind;
    s->fault_severity = severity;
    s->fault_phase = phase;
    s->fault_time = t;
    s->phase_open = 0;
}

/* Energy balance of the capacitor over one period, then the braking resistor. */
static void charge_bus(const tb_plant_cfg_t *c, tb_plant_t *s, double energy)
{
    double lo = s->v_floor * s->v_floor, v;

    if (c->bus != TB_BUS_ONE_QUADRANT) {
        if (energy > 0.0)
            s->e_source += energy;
        s->v_dc = s->v_floor;
        s->resistor_on = 0;
        return;
    }
    v = s->v_dc * s->v_dc - 2.0 * energy / c->bus_c;
    if (v < lo) {
        s->e_source += 0.5 * c->bus_c * (lo - v);
        v = lo;
    }
    s->v_dc = tb_sqrt(v);
    if (s->resistor_enabled == 0 || s->v_dc < c->res_off_v)
        s->resistor_on = 0;
    else if (s->v_dc > c->res_on_v)
        s->resistor_on = 1;
    if (s->resistor_on != 0) {
        double heat = s->v_dc * s->v_dc / c->res_ohm * c->dt;

        v = s->v_dc * s->v_dc - 2.0 * heat / c->bus_c;
        if (v < lo) {
            s->e_source += 0.5 * c->bus_c * (lo - v);
            v = lo;
        }
        s->v_dc = tb_sqrt(v);
        s->e_resistor += heat;
        s->t_res += heat / c->res_c_th;
    }
    s->t_res -= (s->t_res - c->ambient) / (c->res_c_th * c->res_r_th) * c->dt;
}

void tb_plant_step(const tb_plant_cfg_t *c, tb_plant_t *s, double t, const double *duty, int32_t gates)
{
    double d[3], ua, ub, sn, cs, a0, b0, a1, b1, i0[3], i1[3], e[3], ea, eb, k0, energy, r_abc[3], t1 = t + c->dt, added;
    int32_t k, largest = 0, faulted = 0, open = -1;
    vec_t x0, x;

    d[0] = s->pend_a * s->v_dc; d[1] = s->pend_b * s->v_dc; d[2] = s->pend_c * s->v_dc;
    s->pend_a = tb_clip(duty[0], 0.0, 1.0);
    s->pend_b = tb_clip(duty[1], 0.0, 1.0);
    s->pend_c = tb_clip(duty[2], 0.0, 1.0);
    s->gates = gates;
    s->load = load_torque(c, s);
    s->ripple_nm = fault_on(s, TB_FAULT_RIPPLE, t) ? s->fault_severity * c->nominal_torque : 0.0;
    s->braked = 0;
    if (gates == 0 && c->brake_nm > 0.0 && s->load_type == TB_LOAD_CONSTANT && s->load_cmd != 0.0) { /* holding brake: output open and a load that pushes */
        s->load += c->brake_nm * tb_clip(s->omega / c->load_smooth, -1.0, 1.0);
        s->braked = 1;
    }

    x0.d = s->i_d; x0.q = s->i_q; x0.w = s->omega; x0.t = s->theta;
    tb_sincos(x0.t, &sn, &cs);
    a0 = cs * x0.d - sn * x0.q;
    b0 = sn * x0.d + cs * x0.q;
    to_abc(a0, b0, i0);
    if (gates != 0) {
        to_ab(d, &ua, &ub);
        k0 = -s->v_dc * c->dead_time / c->dt;
        for (k = 0; k < 3; k++)
            e[k] = k0 * tb_clip(i0[k] / DEAD_TIME_FADE_A, -1.0, 1.0);
        to_ab(e, &ea, &eb);
        ua += ea;
        ub += eb;
    } else { /* the diodes oppose the phase currents with half the bus voltage */
        for (k = 0; k < 3; k++) {
            e[k] = -0.5 * s->v_dc * sign(i0[k]);
            if (tb_fabs(i0[k]) > tb_fabs(i0[largest]))
                largest = k;
        }
        to_ab(e, &ua, &ub);
    }

    if (fault_on(s, TB_FAULT_OPEN_PHASE, t) || fault_on(s, TB_FAULT_RESISTANCE, t) || c->age_kind == TB_AGE_RESISTANCE)
        faulted = 1;
    if (faulted == 0 || (s->fault == TB_FAULT_OPEN_PHASE && s->phase_open == 0))
        x = rk4(c, s, x0, ua, ub);
    else
        x = x0;
    if (fault_on(s, TB_FAULT_OPEN_PHASE, t) && s->phase_open == 0) { /* it opens when its current crosses zero */
        tb_sincos(x.t, &sn, &cs);
        to_abc(cs * x.d - sn * x.q, sn * x.d + cs * x.q, i1);
        if (i0[s->fault_phase] * i1[s->fault_phase] <= 0.0 || t - s->fault_time >= OPEN_PHASE_FORCE_S)
            s->phase_open = 1;
        else if (c->age_kind != TB_AGE_RESISTANCE)
            faulted = 0;
    }
    if (faulted != 0) {
        for (k = 0; k < 3; k++)
            r_abc[k] = s->r_s;
        if (fault_on(s, TB_FAULT_RESISTANCE, t))
            r_abc[s->fault_phase] *= 1.0 + s->fault_severity;
        if (c->age_kind == TB_AGE_RESISTANCE)
            r_abc[c->age_phase] *= 1.0 + ageing(c, TB_AGE_RESISTANCE, t);
        if (s->phase_open != 0)
            open = s->fault_phase;
        x = phase_step(c, s, x0, ua, ub, r_abc, open);
    }
    tb_sincos(x.t, &sn, &cs);
    a1 = cs * x.d - sn * x.q;
    b1 = sn * x.d + cs * x.q;
    if (gates == 0 && (faulted == 0 || c->block_faulted != 0)) {
        /* once the freewheeling current has reversed it stays at zero while the back-EMF is under V_dc */
        double top = tb_fabs(i0[largest]);

        to_abc(a1, b1, i1);
        if (TB_SQRT3 * s->psi * c->pole_pairs * tb_fabs(x.w) < s->v_dc && (i1[largest] * i0[largest] <= 0.0 || top < 1.0))
            x.d = x.q = a1 = b1 = 0.0;
    }
    if (s->braked != 0 && tb_fabs(x.w) < c->load_smooth && tb_fabs(s->load_cmd) <= c->brake_nm)
        x.w = 0.0;

    energy = 0.75 * (ua * (a0 + a1) + ub * (b0 + b1)) * c->dt; /* with the currents after the block (H5) */
    s->p_motor = energy / c->dt;
    s->e_motor += energy;
    if (energy < 0.0)
        s->e_returned -= energy;
    s->e_load += 0.5 * s->load * (x0.w + x.w) * c->dt;
    s->e_friction += 0.5 * c->b * (x0.w * x0.w + x.w * x.w) * c->dt;
    charge_bus(c, s, energy);
    s->torque_shaft = s->load + c->j_load * (x.w - x0.w) / c->dt;
    s->torque_meter += (s->torque_shaft - s->torque_meter) * (c->dt / METER_FILTER_S);

    s->i_d = x.d;
    s->i_q = x.q;
    s->omega = x.w;
    s->turns += (x.t - x0.t) / (c->pole_pairs * TB_TWO_PI);
    s->theta = tb_wrap(x.t / c->pole_pairs) * c->pole_pairs;
    s->u_a = ua;
    s->u_b = ub;
    added = 1.5 * s->r_s * (x.d * x.d + x.q * x.q);
    s->e_copper += added * c->dt;
    if (faulted != 0) { /* the twin heats the winding with the healthy resistance; the energy has the real one */
        to_abc(a1, b1, i1);
        s->e_copper += (r_abc[0] * i1[0] * i1[0] + r_abc[1] * i1[1] * i1[1] + r_abc[2] * i1[2] * i1[2] - added) * c->dt;
    }
    tb_plant_temperatures(c, s, added);
    apply_temperature(c, s, t1);
    s->torque = 1.5 * c->pole_pairs * (s->psi + (c->l_d - c->l_q) * s->i_d) * s->i_q;
    sense(c, s, t1, 0);
}
