/*
 * testbench_align.c - control/startup.py in C: how a drive with an incremental encoder finds its angle.
 *
 * A STUDY, NOT IN THE FIRMWARE. Sensor offsets with the gates off, a field at two angles 90 degrees apart, a check that the rotor
 * followed, and a slow turn until the index, whose angle was written down at commissioning. The controller is spade_ctrl_step() and
 * spade_ctrl_step_current() of twin/csrc, with its own parameters. The sequence sees what a firmware would see; only the encoder
 * function below knows the true angle, to say when the index passes. SIMULATED.
 */
#include "testbench_run.h"

static double mechanical(const tb_cfg_t *c, const tb_plant_t *p)
{
    return p->turns * TB_TWO_PI + c->plant.theta0 / c->plant.pole_pairs;
}

/* The counter starts from zero when it gets power: the angle of the rotor is not known. */
void tb_align_power(const tb_cfg_t *c, tb_align_t *a, const tb_plant_t *p)
{
    a->turned = a->latched = a->zero = 0.0;
    a->last_theta = p->meas_theta;
    a->last_mech = mechanical(c, p);
    a->known = a->reason = a->stage = a->index_seen = 0;
    a->offset[0] = a->offset[1] = a->offset[2] = 0.0;
}

/* Every period: the angle turned since power-on and, if the index passed forwards, that angle at the index, exact to one count. */
void tb_align_encoder(const tb_cfg_t *c, tb_align_t *a, const tb_plant_t *p)
{
    double mech = mechanical(c, p), before = tb_wrap(a->last_mech - c->al_index), now = tb_wrap(mech - c->al_index), stored;

    a->turned += tb_wrap(p->meas_theta - a->last_theta);
    a->index_seen = c->index_present != 0 && before < 0.0 && now >= 0.0 && now - before < TB_PI ? 1 : 0;
    a->last_theta = p->meas_theta;
    a->last_mech = mech;
    stored = tb_wrap(c->al_index * c->plant.pole_pairs + c->plant.enc_offset);
    if (c->plant.enc_step > 0.0)
        stored = tb_rint(stored / c->plant.enc_step) * c->plant.enc_step;
    a->latched = a->turned - tb_wrap(p->meas_theta - stored);
}

void tb_align_begin(tb_align_t *a)
{
    a->k = a->found_k = 0;
    a->stage = TB_ALIGN_OFFSETS;
    a->reason = a->known = 0;
    a->offset[0] = a->offset[1] = a->offset[2] = 0.0;
    a->zero = a->first = a->from = a->sum = 0.0;
    a->used = a->turned_at_begin = a->turned;
}

static int32_t at(const tb_cfg_t *c, double seconds)
{
    return (int32_t)tb_rint(seconds / c->plant.dt);
}

/* Mean of the angle turned in the last periods before `end`, and whether the rotor was still. 1 in the last of them. */
static int32_t window(const tb_cfg_t *c, tb_align_t *a, int32_t k, int32_t end, double turned, double *mean, int32_t *still)
{
    int32_t n = at(c, c->al_window_s);

    if (k < end - n || k >= end)
        return 0;
    if (k == end - n) {
        a->sum = 0.0;
        a->lo = a->hi = turned;
    }
    a->sum += turned;
    a->lo = turned < a->lo ? turned : a->lo;
    a->hi = turned > a->hi ? turned : a->hi;
    if (k != end - 1)
        return 0;
    *mean = a->sum / n;
    *still = a->hi - a->lo <= c->al_still ? 1 : 0;
    return 1;
}

static void fail(tb_align_t *a, int32_t reason)
{
    if (a->stage == TB_ALIGN_FAILED)
        return;
    a->reason = reason;
    a->stage = TB_ALIGN_FAILED;
}

/* One control period. The measurement is changed into what the controller of this step must believe. */
void tb_align_step(const tb_cfg_t *c, tb_align_t *a, spade_ctrl_t *ctrl, spade_meas_t *m, const tb_plant_t *p, spade_out_t *o)
{
    const double t1 = c->al_calibrate_s, t2 = t1 + c->al_ramp_s, t3 = t2 + c->al_hold_s, t4 = t3 + c->al_move_s, t5 = t4 + c->al_settle_s;
    const int32_t k_cal = at(c, t1), k_ramp = at(c, t2), k_first = at(c, t3), k_move = at(c, t4), k_align = at(c, t5), k = a->k;
    const double turned = a->turned - a->turned_at_begin, omega = p->meas_omega;
    double mean = 0.0;
    int32_t still = 0;

    a->k += 1;
    if (k < k_cal) { /* gates off */
        a->offset[0] += p->meas_i_a / k_cal;
        a->offset[1] += p->meas_i_b / k_cal;
        a->offset[2] += p->meas_i_c / k_cal;
        return;
    }
    tb_align_currents(a, m, p);
    if (k < k_align) {
        const double share = tb_clip((double)(k - k_first) / (k_move - k_first), 0.0, 1.0), ramp = (double)(k - k_cal) / (k_ramp - k_cal);
        const double amp = c->al_current * (ramp < 1.0 ? ramp : 1.0), most = c->al_damping_share * amp, i_q = tb_clip(-c->al_damping * omega, -most, most);

        a->stage = k < k_first ? TB_ALIGN_FIRST : TB_ALIGN_SECOND;
        a->used = 0.5 * TB_PI * share;
        m->theta_e = (float)a->used;
        m->omega_m = 0.0f;
        spade_ctrl_step_current(ctrl, m, (float)tb_sqrt(amp * amp - i_q * i_q), (float)i_q, o);
        if (tb_fabs(omega) > c->al_runaway_speed || tb_fabs(turned) > c->al_runaway_turns * TB_TWO_PI)
            fail(a, TB_ALIGN_RUNAWAY);
        if (window(c, a, k, k_first, turned, &mean, &still) != 0) {
            a->first = mean;
            if (still == 0)
                fail(a, TB_ALIGN_NOT_STILL);
        }
        if (window(c, a, k, k_align, turned, &mean, &still) != 0) {
            a->zero = 0.5 * TB_PI - mean - a->turned_at_begin;
            if (still == 0)
                fail(a, TB_ALIGN_NOT_STILL);
            if (tb_fabs(mean - a->first - 0.5 * TB_PI) > c->al_follow)
                fail(a, TB_ALIGN_NOT_FOLLOWED);
            a->from = turned;
            if (a->stage != TB_ALIGN_FAILED)
                a->stage = TB_ALIGN_SEARCH;
        }
        return;
    }
    if (a->stage == TB_ALIGN_SEARCH && a->index_seen != 0) {
        a->zero = c->al_index * c->plant.pole_pairs - a->latched + c->plant.enc_offset;
        a->found_k = k;
        a->stage = TB_ALIGN_FOUND;
    }
    if (a->stage == TB_ALIGN_FOUND && k - a->found_k >= at(c, c->al_after_s)) {
        a->stage = TB_ALIGN_DONE;
        a->known = 1;
    }
    if (a->stage == TB_ALIGN_SEARCH && tb_fabs(turned - a->from) > c->al_turns * TB_TWO_PI * c->plant.pole_pairs)
        fail(a, TB_ALIGN_NO_INDEX);
    if (a->stage == TB_ALIGN_SEARCH && k >= at(c, t5 + c->al_search_s) - 1)
        fail(a, TB_ALIGN_TOO_LONG);
    a->used = tb_wrap(a->turned + a->zero);
    m->theta_e = (float)a->used;
    m->omega_m = (float)omega;
    {
        double reference = c->al_accel * (k - k_align + 1) * c->plant.dt; /* from zero: the frozen-sensor protection judges from 5 rad/s */

        spade_ctrl_step(ctrl, m, (float)(reference < c->al_speed ? reference : c->al_speed), o);
    }
}

/* The offsets measured with the gates off stay subtracted from then on. */
void tb_align_currents(const tb_align_t *a, spade_meas_t *m, const tb_plant_t *p)
{
    m->i_a = (float)(p->meas_i_a - a->offset[0]);
    m->i_b = (float)(p->meas_i_b - a->offset[1]);
    m->i_c = (float)(p->meas_i_c - a->offset[2]);
}
