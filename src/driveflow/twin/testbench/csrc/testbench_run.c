/* testbench_run.c - one control period of the bench, its record, and the functions Python and JavaScript call. */
#include "testbench_run.h"

#if defined(__wasm__)
#define TB_API(name) __attribute__((export_name(#name)))
void *memcpy(void *d, const void *s, __SIZE_TYPE__ n)
{
    unsigned char *a = d;
    const unsigned char *b = s;

    while (n--)
        *a++ = *b++;
    return d;
}
void *memset(void *d, int v, __SIZE_TYPE__ n)
{
    unsigned char *a = d;

    while (n--)
        *a++ = (unsigned char)v;
    return d;
}
#else
#define TB_API(name) __attribute__((visibility("default")))
#endif

/* Another library of the same program can leave the processor rounding very small numbers to zero, and then a run ends with
 * other bits (finding S-32). The engine sets the standard mode when it computes and gives back the one it found. */
#if defined(__x86_64__)
static inline uint32_t own_mode(void)
{
    uint32_t found = __builtin_ia32_stmxcsr();

    __builtin_ia32_ldmxcsr(0x1F80U);
    return found;
}
static inline void give_back(const uint32_t *found) { __builtin_ia32_ldmxcsr(*found); }
#define TB_STANDARD_MODE uint32_t found_mode __attribute__((cleanup(give_back))) = own_mode()
#elif defined(__aarch64__)
static inline uint64_t own_mode(void)
{
    uint64_t found;

    __asm__ volatile("mrs %0, fpcr" : "=r"(found));
    __asm__ volatile("msr fpcr, %0" : : "r"((uint64_t)0) : "memory");
    return found;
}
static inline void give_back(const uint64_t *found) { __asm__ volatile("msr fpcr, %0" : : "r"(*found) : "memory"); }
#define TB_STANDARD_MODE uint64_t found_mode __attribute__((cleanup(give_back))) = own_mode()
#else
#define TB_STANDARD_MODE (void)0 /* WebAssembly has no other mode */
#endif

#define STILL_PERIODS 500         /* 50 ms under omega_stop before the output opens */
#define STOP_TIMEOUT_PERIODS 200000
#define FIRST_BIN_PERIODS 10
#define FIRST_SAVE_PERIODS 1000
#define READY_SHARE 0.99
#define MESSAGE_GAP_S 1.0         /* the resistor switches many times in one stop: one event */

/* ------------------------------------------------------------------------------------ record */
static void event(tb_log_t *l, const tb_state_t *s, double dt, int32_t code, double a, double b)
{
    int32_t chatty = code == 6 || code == 15 || code == 16 || code == 17 || code == 24;
    tb_event_t *e;

    if (l == 0)
        return;
    if (l->events >= TB_MAX_EVENTS - (chatty != 0 ? TB_RESERVED_EVENTS : 0)) {
        l->events_dropped += 1;
        return;
    }
    e = &l->event[l->events++];
    e->t = s->k * dt;
    e->code = code;
    e->a = a;
    e->b = b;
}

static void record(tb_log_t *l, const float *v)
{
    tb_bin_t *b = l->bin[l->bins];
    int32_t i, k;

    if (l->in_bin == 0) {
        for (i = 0; i < TB_NSIG; i++)
            b[i].lo = b[i].hi = b[i].sum = v[i];
    } else {
        for (i = 0; i < TB_NSIG; i++) {
            b[i].lo = v[i] < b[i].lo ? v[i] : b[i].lo;
            b[i].hi = v[i] > b[i].hi ? v[i] : b[i].hi;
            b[i].sum += v[i];
        }
    }
    l->in_bin += 1;
    if (l->in_bin < l->bin_periods)
        return;
    l->in_bin = 0;
    l->bins += 1;
    if (l->bins < TB_BINS)
        return;
    for (k = 0; k < TB_BINS / 2; k++) /* full: two bins become one, twice as long */
        for (i = 0; i < TB_NSIG; i++) {
            const tb_bin_t *p = &l->bin[2 * k][i], *q = &l->bin[2 * k + 1][i];
            tb_bin_t m;

            m.lo = p->lo < q->lo ? p->lo : q->lo;
            m.hi = p->hi > q->hi ? p->hi : q->hi;
            m.sum = p->sum + q->sum;
            l->bin[k][i] = m;
        }
    l->bins = TB_BINS / 2;
    l->bin_periods *= 2;
}

static void save_point(tb_log_t *l, const tb_state_t *s)
{
    int32_t i;

    if (s->k % l->save_periods != 0)
        return;
    if (l->saves == TB_SAVES) { /* full: every second point goes, so there are always at least 200 */
        for (i = 0; 2 * i < TB_SAVES; i++) {
            l->save[i] = l->save[2 * i];
            l->save_k[i] = l->save_k[2 * i];
        }
        l->saves = TB_SAVES / 2;
        l->save_periods *= 2;
        if (s->k % l->save_periods != 0)
            return;
    }
    l->save[l->saves] = *s;
    l->save[l->saves].ctrl.p = 0;
    l->save_k[l->saves++] = s->k;
}

/* ------------------------------------------------------------------------------------ commands and mode */
static int32_t periods(double seconds, double dt)
{
    return (int32_t)tb_rint(seconds / dt);
}

static void enter_segment(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l, int32_t n)
{
    s->segment = n;
    s->segment_k = 0;
    s->segment_from = s->target;
    s->load_from = s->load_target;
    s->plant.load_type = c->segment[n].load_type;
    event(l, s, c->plant.dt, 6, (double)n, (double)s->cycle);
}

static void start(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l)
{
    spade_ctrl_init(&s->ctrl, &c->ctrl);
    s->trips = s->first_trip = s->link_warned = 0;
    s->run_k = s->cycle = s->stopped_for = s->steady_for = s->settled_for = 0;
    s->phase = TB_PHASE_RUNNING;
    s->boards.det_alarm = s->boards.windows_scored = s->boards.windows_over = 0;
    s->target = s->load_target = 0.0;
    event(l, s, c->plant.dt, 3, 0.0, 0.0);
    if (c->manual == 0)
        enter_segment(c, s, l, 0);
}

static void stop(const tb_cfg_t *c, tb_state_t *s)
{
    s->phase = TB_PHASE_STOPPING;
    s->stopped_for = s->run_k = 0;
    if (c->torque_control != 0) /* the stop is always in speed control, from the present speed */
        spade_ctrl_init(&s->ctrl, &c->ctrl);
}

static void apply(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l, const tb_command_t *m)
{
    const double dt = c->plant.dt, t = s->k * dt;
    int32_t refused = 0;

    switch (m->id) {
    case TB_CMD_POWER:
        if (m->a != 0.0 && s->phase == TB_PHASE_OFF) {
            s->phase = TB_PHASE_PRECHARGE;
            tb_align_power(c, &s->align, &s->plant);
            event(l, s, dt, 1, 0.0, 0.0);
        } else if (m->a == 0.0 && s->phase != TB_PHASE_OFF) {
            s->phase = TB_PHASE_OFF;
            event(l, s, dt, 21, 0.0, 0.0);
        } else {
            refused = 1;
        }
        break;
    case TB_CMD_RUN: /* only with the bus charged and, after a trip or a stop button, with the rearm done */
        if (s->phase != TB_PHASE_READY) {
            refused = 1;
        } else if (c->alignment != 0 && s->align.known == 0) {
            spade_ctrl_init(&s->ctrl, &c->align_ctrl);
            s->trips = s->first_trip = s->link_warned = 0;
            tb_align_begin(&s->align);
            s->phase = TB_PHASE_ALIGNING;
            event(l, s, dt, 25, 0.0, 0.0);
        } else {
            start(c, s, l);
        }
        break;
    case TB_CMD_STOP:
        if (s->phase == TB_PHASE_RUNNING) {
            stop(c, s);
            event(l, s, dt, 4, 0.0, 0.0);
        } else if (s->phase == TB_PHASE_ALIGNING) { /* 20 A and 5 rad/s at most: the output opens */
            s->phase = TB_PHASE_READY;
            event(l, s, dt, 4, 0.0, 0.0);
        } else {
            refused = 1;
        }
        break;
    case TB_CMD_ESTOP:
        if (s->phase == TB_PHASE_ESTOP) {
            refused = 1;
            break;
        }
        event(l, s, dt, 8, s->plant.omega, 0.0);
        s->phase = TB_PHASE_ESTOP;
        break;
    case TB_CMD_REARM: /* releases the button and resets the controller: its integrators ran without a motor */
        if (s->phase == TB_PHASE_ESTOP || s->phase == TB_PHASE_TRIPPED) {
            s->phase = s->plant.v_floor >= c->plant.v_source ? TB_PHASE_READY : TB_PHASE_PRECHARGE;
            s->trips = s->first_trip = s->link_warned = 0;
            spade_ctrl_init(&s->ctrl, &c->ctrl);
            event(l, s, dt, 9, 0.0, 0.0);
        } else {
            refused = 1;
        }
        break;
    case TB_CMD_SETPOINT:
        if (c->manual != 0) {
            s->setpoint = m->a;
            event(l, s, dt, 16, m->a, 0.0);
        } else {
            refused = 1;
        }
        break;
    case TB_CMD_LOAD:
        if (c->manual != 0) {
            s->load_from = m->a;
            s->plant.load_type = (int32_t)m->b;
            event(l, s, dt, 17, m->a, m->b);
        } else {
            refused = 1;
        }
        break;
    case TB_CMD_FAULT:
        tb_plant_fault(&s->plant, t, (int32_t)m->a, m->b, (int32_t)m->c);
        event(l, s, dt, m->a != 0.0 ? 10 : 11, m->a, m->b);
        break;
    case TB_CMD_RESISTOR:
        s->plant.resistor_enabled = m->a != 0.0 ? 1 : 0;
        event(l, s, dt, m->a != 0.0 ? 22 : 23, 0.0, 0.0);
        break;
    case TB_CMD_LINK:
        s->boards.link_up = m->a != 0.0 ? 1 : 0;
        event(l, s, dt, m->a != 0.0 ? 13 : 12, 1.0, 0.0);
        break;
    case TB_CMD_LINK_UP:
        s->boards.rpi_up_ok = m->a != 0.0 ? 1 : 0;
        event(l, s, dt, m->a != 0.0 ? 13 : 12, 2.0, 0.0);
        break;
    default:
        refused = 1;
    }
    if (refused != 0)
        event(l, s, dt, 20, (double)m->id, (double)s->phase);
}

/* What the operating mode asks for in this period. */
static void mode(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l)
{
    const double dt = c->plant.dt;
    double target = s->target, load = s->load_target;

    if (s->phase != TB_PHASE_RUNNING) {
        s->target = 0.0;                    /* the load does not vanish when the drive stops */
        if (s->phase == TB_PHASE_READY || s->phase == TB_PHASE_OFF || s->phase == TB_PHASE_PRECHARGE || s->phase == TB_PHASE_ALIGNING)
            s->load_target = c->manual != 0 ? s->load_from : 0.0;
        s->steady_for = 0;
        return;
    }
    if (c->total_s > 0.0 && s->run_k >= periods(c->total_s, dt)) {
        event(l, s, dt, 18, (double)s->cycle, 0.0);
        stop(c, s);
        s->target = 0.0;
        return;
    }
    if (c->manual != 0) {
        s->target = s->setpoint;
        s->load_target = s->load_from;
    } else {
        const tb_segment_t *g = &c->segment[s->segment];
        double share;

        if (s->segment_k >= periods(g->duration_s, dt)) {
            int32_t n = s->segment + 1;

            if (n >= c->segments) {
                n = 0;
                s->cycle += 1;
            }
            enter_segment(c, s, l, n);
            g = &c->segment[n];
        }
        share = g->ramp_s > 0.0 ? tb_clip(s->segment_k * dt / g->ramp_s, 0.0, 1.0) : 1.0;
        s->target = s->segment_from + share * (g->value - s->segment_from);
        s->load_target = s->load_from + share * (g->load_nm - s->load_from);
        s->segment_k += 1;
    }
    s->steady_for = s->target == target && s->load_target == load ? s->steady_for + 1 : 0;
    s->run_k += 1;
}

/* The detector was measured at a constant speed and load: only there it has an opinion. */
static void watch(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l, int32_t before)
{
    tb_boards_t *b = &s->boards;
    double near = 0.02 * tb_fabs(s->target);

    if (c->topology < 2 || c->detector != 1 || c->torque_control != 0)
        return;
    if (s->steady_for == 0) {
        if (b->det_state != TB_DET_CHANGING)
            tb_detector_restart(b, TB_DET_CHANGING);
    }
    /* near the target is not settled: a reference learned on the tail of a ramp gives false alarms on a healthy machine (AI-N89) */
    s->settled_for = s->steady_for != 0 && tb_fabs(s->reference - s->target) < 0.01 && tb_fabs(s->plant.meas_omega - s->target) < (near > 2.0 ? near : 2.0) ? s->settled_for + 1 : 0;
    if (b->det_state == TB_DET_CHANGING && s->settled_for > 0 && s->settled_for * c->plant.dt >= c->det_settle_s)
        tb_detector_restart(b, TB_DET_REFERENCE);
    if (before != TB_DET_REFERENCE && b->det_state == TB_DET_REFERENCE)
        event(l, s, c->plant.dt, 24, 0.0, 0.0);
}

/* ------------------------------------------------------------------------------------ one period */
static void torque_references(const spade_params_t *p, double torque, float *i_d, float *i_q)
{
    float pos = (float)(tb_clip(tb_fabs(torque) / (double)p->t_max, 0.0, 1.0) * (SPADE_TABLE_POINTS - 1)), frac;
    int32_t k = (int32_t)pos;

    if (k > SPADE_TABLE_POINTS - 2)
        k = SPADE_TABLE_POINTS - 2;
    frac = pos - (float)k;
    *i_d = p->table_d[k] + frac * (p->table_d[k + 1] - p->table_d[k]);
    *i_q = p->table_q[k] + frac * (p->table_q[k + 1] - p->table_q[k]);
    if (torque < 0.0)
        *i_q = -*i_q;
}

static void period(const tb_cfg_t *c, tb_state_t *s, tb_log_t *l, const tb_log_t *commands, float *out)
{
    const double dt = c->plant.dt, t = s->k * dt;
    tb_plant_t *p = &s->plant;
    double duty[3] = {0.5, 0.5, 0.5}, source = p->e_source;
    int32_t gates = 0, alarm = s->boards.det_alarm, watched = s->boards.det_state, burning = p->resistor_on;
    uint32_t flags;
    float reference;

    while (s->next_command < commands->commands && commands->command[s->next_command].k <= s->k)
        apply(c, s, l, &commands->command[s->next_command++]);
    if (s->phase == TB_PHASE_PRECHARGE) {
        p->v_floor += (c->plant.v_source - p->v_floor) * (dt / c->precharge_s);
        if (p->v_floor >= READY_SHARE * c->plant.v_source) {
            p->v_floor = c->plant.v_source;
            s->phase = TB_PHASE_READY;
            event(l, s, dt, 2, p->v_floor, 0.0);
        }
    } else if (s->phase == TB_PHASE_OFF) {
        p->v_dc *= 1.0 - dt / c->discharge_s;
        p->v_floor = p->v_dc;
    }
    mode(c, s, l);
    p->load_cmd = s->load_target;

    s->meas.i_a = (float)p->meas_i_a;
    s->meas.i_b = (float)p->meas_i_b;
    s->meas.i_c = (float)p->meas_i_c;
    s->meas.theta_e = (float)p->meas_theta;
    s->meas.omega_m = (float)p->meas_omega;
    s->meas.v_dc = (float)p->meas_v_dc;
    s->meas.temp_c = (float)p->meas_temp;
    reference = tb_boards_before(c, &s->boards, p, s->k, s->target, &flags);
    s->reference = (double)reference;
    watch(c, s, l, watched);
    s->out.duty_a = s->out.duty_b = s->out.duty_c = 0.5f;
    s->out.enable = 0U;
    if (c->alignment != 0 && s->phase != TB_PHASE_OFF)
        tb_align_encoder(c, &s->align, p);
    s->ctrl.p = s->phase == TB_PHASE_ALIGNING ? &c->align_ctrl : &c->ctrl;
    if (s->phase == TB_PHASE_RUNNING || s->phase == TB_PHASE_STOPPING || s->phase == TB_PHASE_ALIGNING) {
        s->meas.flags = flags;
        s->runs_ctrl += 1;
        if (s->align.known != 0) { /* from here on, the angle of the counter and the currents without their offset */
            s->align.used = tb_wrap(s->align.turned + s->align.zero);
            s->meas.theta_e = (float)s->align.used;
            tb_align_currents(&s->align, &s->meas, p);
        }
        if (s->phase == TB_PHASE_ALIGNING) {
            tb_align_step(c, &s->align, &s->ctrl, &s->meas, p, &s->out);
        } else if (c->torque_control != 0 && s->phase == TB_PHASE_RUNNING) {
            float i_d, i_q;

            torque_references(&c->ctrl, tb_clip((double)reference, -c->torque_limit, c->torque_limit), &i_d, &i_q);
            spade_ctrl_step_current(&s->ctrl, &s->meas, i_d, i_q, &s->out);
        } else {
            spade_ctrl_step(&s->ctrl, &s->meas, reference, &s->out);
        }
        gates = (s->out.enable & SPADE_OUT_VALID) != 0U ? 1 : 0;
        if (gates != 0) {
            duty[0] = s->out.duty_a;
            duty[1] = s->out.duty_b;
            duty[2] = s->out.duty_c;
        }
        s->trips = (int32_t)s->ctrl.safety.trips;
        s->first_trip = (int32_t)s->ctrl.safety.first_trip;
        if ((s->trips & (int32_t)SPADE_TRIP_LINK) != 0 && s->link_warned == 0) {
            s->link_warned = 1;
            event(l, s, dt, 14, p->omega, 0.0);
        }
        if (s->phase == TB_PHASE_ALIGNING && s->trips == 0) {
            if (s->align.stage == TB_ALIGN_FAILED) { /* it says so, and the drive does not start */
                gates = 0;
                s->phase = TB_PHASE_READY;
                event(l, s, dt, 27, (double)s->align.reason, p->omega);
            } else if (s->align.stage == TB_ALIGN_DONE) {
                event(l, s, dt, 26, tb_wrap(s->align.used - p->theta) * (180.0 / TB_PI), p->turns);
                start(c, s, l);
            }
        } else if (gates == 0) {
            s->phase = TB_PHASE_TRIPPED;
            event(l, s, dt, 7, (double)s->trips, p->omega);
        } else if (s->phase == TB_PHASE_STOPPING) {
            s->run_k += 1;
            s->stopped_for = tb_fabs(p->meas_omega) < (double)c->ctrl.limits.omega_stop ? s->stopped_for + 1 : 0;
            if (s->stopped_for > STILL_PERIODS || s->run_k > STOP_TIMEOUT_PERIODS) {
                s->phase = TB_PHASE_READY;
                gates = 0;
                event(l, s, dt, 5, p->omega, 0.0);
            }
        }
    }
    s->duty_a = duty[0];
    s->duty_b = duty[1];
    s->duty_c = duty[2];
    tb_boards_after(c, &s->boards, s, s->k, reference);
    tb_plant_step(&c->plant, p, t, duty, gates);
    s->k += 1;

    if (alarm == 0 && s->boards.det_alarm != 0)
        event(l, s, dt, 19, (double)s->boards.score, (double)s->boards.from_network);
    if (l != 0 && burning == 0 && p->resistor_on != 0) {
        int32_t i = l->events - 1;

        while (i >= 0 && l->event[i].code != 15 && s->k * dt - l->event[i].t < MESSAGE_GAP_S)
            i--;
        if (i < 0 || l->event[i].code != 15 || s->k * dt - l->event[i].t >= MESSAGE_GAP_S)
            event(l, s, dt, 15, p->v_dc, 0.0);
    }

    out[TB_SIG_omega] = (float)p->omega;
    out[TB_SIG_reference] = reference;
    out[TB_SIG_torque] = (float)p->torque;
    out[TB_SIG_load] = (float)p->load;
    out[TB_SIG_torque_shaft] = (float)p->torque_shaft;
    out[TB_SIG_i_a] = (float)p->i_a;
    out[TB_SIG_i_b] = (float)p->i_b;
    out[TB_SIG_i_c] = (float)p->i_c;
    out[TB_SIG_current] = (float)tb_sqrt(p->i_d * p->i_d + p->i_q * p->i_q);
    out[TB_SIG_v_dc] = (float)p->v_dc;
    out[TB_SIG_t_winding] = (float)p->t_w;
    out[TB_SIG_t_housing] = (float)p->t_h;
    out[TB_SIG_t_resistor] = (float)p->t_res;
    out[TB_SIG_i_d] = (float)p->i_d;
    out[TB_SIG_i_q] = (float)p->i_q;
    out[TB_SIG_p_source] = (float)((p->e_source - source) / dt);
    out[TB_SIG_score] = s->boards.score;
}

/* ------------------------------------------------------------------------------------ interface */
static tb_state_t *which(tb_sim_t *m, int32_t review)
{
    return review != 0 ? &m->review : &m->live;
}

TB_API(tb_sizeof) int32_t tb_sizeof(int32_t what)
{
    switch (what) {
    case 0: return (int32_t)sizeof(tb_sim_t);
    case 1: return (int32_t)sizeof(tb_cfg_t);
    case 2: return (int32_t)sizeof(tb_plant_cfg_t);
    case 3: return (int32_t)sizeof(tb_segment_t);
    case 4: return (int32_t)sizeof(spade_params_t);
    case 5: return (int32_t)sizeof(spade_dnet_t);
    case 6: return (int32_t)__builtin_offsetof(tb_cfg_t, seed);
    case 7: return (int32_t)__builtin_offsetof(tb_cfg_t, segment);
    case 8: return (int32_t)__builtin_offsetof(tb_cfg_t, ctrl);
    case 9: return (int32_t)__builtin_offsetof(tb_cfg_t, det);
    case 10: return (int32_t)__builtin_offsetof(tb_cfg_t, net);
    case 17: return (int32_t)__builtin_offsetof(tb_cfg_t, align_ctrl);
    case 11: return (int32_t)sizeof(tb_bin_t);
    case 12: return (int32_t)sizeof(tb_event_t);
    case 13: return (int32_t)sizeof(tb_command_t);
    case 14: return TB_NSIG;
    case 15: return TB_ABI;
    case 16: return TB_RING;
    default: return -1;
    }
}

/* The state has the same octets in WebAssembly (pointers of 4) and here (pointers of 8) only if the controller, whose first
 * member is a pointer, starts at a multiple of 8. */
_Static_assert(__builtin_offsetof(tb_state_t, ctrl) % 8 == 0, "add or remove one int32_t before ctrl");

TB_API(tb_start) void tb_start(tb_sim_t *m)
{
    TB_STANDARD_MODE;
    const tb_cfg_t *c = &m->cfg;
    tb_state_t *s = &m->live;
    tb_log_t *l = &m->log;
    unsigned char *p = (unsigned char *)s;
    uint32_t i;

    for (i = 0; i < sizeof *s; i++)
        p[i] = 0;
    p = (unsigned char *)m->ring;
    for (i = 0; i < sizeof m->ring; i++)
        p[i] = 0;
    l->bins = l->in_bin = l->saves = l->commands = l->events = l->events_dropped = 0;
    l->bin_periods = FIRST_BIN_PERIODS;
    l->save_periods = FIRST_SAVE_PERIODS;
    tb_plant_init(&c->plant, &s->plant, c->seed);
    tb_boards_init(c, &s->boards);
    s->plant.load_type = c->load_type;
    spade_ctrl_init(&s->ctrl, &c->ctrl);
    if (c->start_running != 0) {
        start(c, s, l);
    } else {
        s->phase = TB_PHASE_OFF;
        s->plant.v_dc = s->plant.v_floor = 0.0;
        s->plant.meas_v_dc = 0.0;
        s->plant.gates = 0;
    }
    if (c->detector == 2 && c->topology >= 2) /* as sil.py: every window counts */
        tb_detector_restart(&s->boards, TB_DET_REFERENCE);
    m->review = *s;
}

/* Written down with the period in which it acts: the same list and seed repeat the run. */
TB_API(tb_command) int32_t tb_command(tb_sim_t *m, int32_t id, double a, double b, double c)
{
    tb_command_t *d;

    if (m->log.commands >= TB_MAX_COMMANDS)
        return 0;
    d = &m->log.command[m->log.commands++];
    d->k = m->live.k;
    d->id = id;
    d->a = a;
    d->b = b;
    d->c = c;
    return 1;
}

/* To repeat a run: the whole list first, in order. */
TB_API(tb_schedule) int32_t tb_schedule(tb_sim_t *m, int32_t k, int32_t id, double a, double b, double c)
{
    if (tb_command(m, id, a, b, c) == 0)
        return 0;
    m->log.command[m->log.commands - 1].k = k;
    return 1;
}

TB_API(tb_run) void tb_run(tb_sim_t *m, int32_t n)
{
    TB_STANDARD_MODE;
    int32_t i;

    m->live.ctrl.p = &m->cfg.ctrl;
    for (i = 0; i < n; i++) {
        float *v = m->ring[0][m->live.k & (TB_RING - 1)];

        save_point(&m->log, &m->live);
        period(&m->cfg, &m->live, &m->log, &m->log, v);
        record(&m->log, v);
    }
}

/* Every signal of n periods, for the metrics of a sweep. No record is kept. */
TB_API(tb_trace) void tb_trace(tb_sim_t *m, int32_t n, float *out)
{
    TB_STANDARD_MODE;
    int32_t i;

    m->live.ctrl.p = &m->cfg.ctrl;
    for (i = 0; i < n; i++)
        period(&m->cfg, &m->live, 0, &m->log, out + i * TB_NSIG);
}

/* The review state goes to period k: from the last saved point, computed again. Returns the periods computed. */
TB_API(tb_seek) int32_t tb_seek(tb_sim_t *m, int32_t k)
{
    TB_STANDARD_MODE;
    tb_log_t *l = &m->log;
    int32_t i = l->saves - 1, from = k > 2 * TB_RING ? k - TB_RING : 0, n = 0;

    if (k > m->live.k)
        k = m->live.k;
    if (k < 0 || l->saves == 0)
        return 0;
    while (i > 0 && l->save_k[i] > from) /* early enough to fill the screen of the oscilloscope */
        i--;
    m->review = l->save[i];
    m->review.ctrl.p = &m->cfg.ctrl;
    while (m->review.k < k) {
        period(&m->cfg, &m->review, 0, l, m->ring[1][m->review.k & (TB_RING - 1)]);
        n++;
    }
    return n;
}

TB_API(tb_review) int32_t tb_review(tb_sim_t *m, int32_t n)
{
    TB_STANDARD_MODE;
    int32_t i;

    m->review.ctrl.p = &m->cfg.ctrl;
    for (i = 0; i < n && m->review.k < m->live.k; i++)
        period(&m->cfg, &m->review, 0, &m->log, m->ring[1][m->review.k & (TB_RING - 1)]);
    return i;
}

/* ---- reading ---- */
/* The angle the controller will receive for the present measurement: the counter with its zero, the field, or the absolute angle. */
static double angle_used(const tb_state_t *s)
{
    if (s->align.known != 0 || s->align.stage == TB_ALIGN_SEARCH || s->align.stage == TB_ALIGN_FOUND)
        return tb_wrap(s->align.turned + s->align.zero + tb_wrap(s->plant.meas_theta - s->align.last_theta));
    return s->phase == TB_PHASE_ALIGNING ? s->align.used : s->plant.meas_theta;
}

#define BOARD(n) (double)s->boards.n
#define TB_READ(X)                                                                                                \
    X(t, s->k * m->cfg.plant.dt) X(k, s->k) X(phase, s->phase) X(omega, p->omega) X(reference, s->reference)      \
    X(target, s->target) X(setpoint, s->setpoint) X(torque, p->torque) X(torque_shaft, p->torque_shaft)           \
    X(torque_meter, p->torque_meter) X(load, p->load) X(load_target, s->load_target) X(load_type, p->load_type)   \
    X(turns, p->turns) X(theta_e, p->theta) X(i_a, p->i_a) X(i_b, p->i_b) X(i_c, p->i_c) X(i_d, p->i_d)           \
    X(i_q, p->i_q) X(i_d_ref, s->ctrl.i_d_ref) X(i_q_ref, s->ctrl.i_q_ref) X(v_dc, p->v_dc) X(t_winding, p->t_w)  \
    X(t_housing, p->t_h) X(t_resistor, p->t_res) X(e_source, p->e_source) X(e_returned, p->e_returned)            \
    X(e_resistor, p->e_resistor) X(e_copper, p->e_copper) X(e_load, p->e_load) X(e_friction, p->e_friction)       \
    X(p_motor, p->p_motor) X(gates, p->gates) X(resistor_on, p->resistor_on)                                      \
    X(resistor_enabled, p->resistor_enabled) X(braked, p->braked) X(fault, p->fault)                              \
    X(fault_severity, p->fault_severity) X(fault_phase, p->fault_phase) X(phase_open, p->phase_open)              \
    X(trips, s->trips) X(first_trip, s->first_trip) X(safety_state, s->ctrl.safety.state)                         \
    X(segment, s->segment) X(cycle, s->cycle) X(run_time, s->run_k * m->cfg.plant.dt)                             \
    X(meas_i_a, p->meas_i_a) X(meas_i_b, p->meas_i_b) X(meas_i_c, p->meas_i_c) X(meas_theta, p->meas_theta)       \
    X(meas_omega, p->meas_omega) X(meas_v_dc, p->meas_v_dc) X(meas_temp, p->meas_temp)                            \
    X(duty_a, s->duty_a) X(duty_b, s->duty_b) X(duty_c, s->duty_c)                                                \
    X(link_up, BOARD(link_up)) X(link_up_rpi, BOARD(rpi_up_ok)) X(reference_age, BOARD(late_ref))                 \
    X(down_sent, BOARD(down.sent)) X(down_lost, BOARD(down.lost)) X(up_sent, BOARD(up.sent))                      \
    X(up_lost, BOARD(up.lost)) X(rpi_sent, BOARD(rpi_down.sent)) X(rpi_lost, BOARD(rpi_down.lost))                \
    X(rejected, BOARD(rx_c2000.rejected) + BOARD(rx_esp.rejected)) X(esp_reference, BOARD(esp_ref))               \
    X(rpi_reference, BOARD(rpi_w)) X(rpi_age_ms, BOARD(esp_age)) X(runs_c2000, BOARD(runs_c2000))                 \
    X(runs_reference, BOARD(runs_reference)) X(runs_detector, BOARD(runs_detector)) X(runs_rpi, BOARD(runs_rpi))  \
    X(det_state, BOARD(det_state)) X(score, BOARD(score)) X(thresholds, BOARD(thresholds))                        \
    X(from_network, BOARD(from_network)) X(det_alarm, BOARD(det_alarm)) X(windows_scored, BOARD(windows_scored))    \
    X(windows_over, BOARD(windows_over)) X(ctrl_count, s->ctrl.count)          \
    X(runs_ctrl, s->runs_ctrl)                                                                                    \
    X(theta_used, angle_used(s)) X(angle_known, s->align.known)             \
    X(align_stage, s->align.stage) X(align_reason, s->align.reason) X(psi, p->psi)

TB_API(tb_read) int32_t tb_read(tb_sim_t *m, int32_t review, double *out)
{
    const tb_state_t *s = which(m, review);
    const tb_plant_t *p = &s->plant;
    int32_t n = 0;

#define X(name, value) out[n++] = (double)(value);
    TB_READ(X)
#undef X
    return n;
}

static const char READ_NAMES[] =
#define X(name, value) #name " "
    TB_READ(X)
#undef X
    ;
static const char SIGNAL_NAMES[] =
#define X(name) #name " "
    TB_SIGNALS(X)
#undef X
    ;
static const char EVENT_NAMES[] =
#define X(code, name) #name " "
    TB_EVENTS(X)
#undef X
    ;

TB_API(tb_names) const char *tb_names(int32_t what)
{
    return what == 0 ? READ_NAMES : (what == 1 ? SIGNAL_NAMES : EVENT_NAMES);
}

TB_API(tb_at) const void *tb_at(tb_sim_t *m, int32_t what)
{
    switch (what) {
    case 0: return &m->cfg;
    case 1: return m->ring[0];
    case 2: return m->ring[1];
    case 3: return m->log.bin;
    case 4: return m->log.event;
    case 5: return m->log.command;
    default: return m;
    }
}

TB_API(tb_count) int32_t tb_count(const tb_sim_t *m, int32_t what)
{
    switch (what) {
    case 0: return m->log.bins;
    case 1: return m->log.bin_periods;
    case 2: return m->log.events;
    case 3: return m->log.events_dropped;
    case 4: return m->log.commands;
    case 5: return m->log.saves;
    case 6: return m->log.in_bin;
    case 7: return m->live.k;
    default: return m->review.k;
    }
}

/* Least-squares slope of the winding temperature, degC/s, as ConditionMonitor of supervisor.py. */
TB_API(tb_trend) double tb_trend(const tb_sim_t *m, int32_t review)
{
    const tb_boards_t *b = review != 0 ? &m->review.boards : &m->live.boards;
    int32_t n = b->trend_n < TB_TREND ? b->trend_n : TB_TREND, i;
    double sx = 0.0, sy = 0.0, sxx = 0.0, sxy = 0.0;

    if (n < 10)
        return 0.0;
    for (i = 0; i < n; i++) {
        double x = 0.1 * i, y = b->trend_temp[(b->trend_n - n + i) % TB_TREND];

        sx += x;
        sy += y;
        sxx += x * x;
        sxy += x * y;
    }
    return (n * sxy - sx * sy) / (n * sxx - sx * sx);
}

/* The state without its one pointer, which has another size in WebAssembly. Returns the number of bytes. */
TB_API(tb_export) int32_t tb_export(tb_sim_t *m, int32_t review, unsigned char *out)
{
    const tb_state_t *s = which(m, review);
    const unsigned char *p = (const unsigned char *)s, *q = (const unsigned char *)&s->ctrl.int_d;
    int32_t head = (int32_t)__builtin_offsetof(tb_state_t, ctrl);
    int32_t tail = (int32_t)(__builtin_offsetof(spade_ctrl_t, safety) + sizeof(spade_safety_t) - __builtin_offsetof(spade_ctrl_t, int_d)), i;

    if (out != 0) {
        for (i = 0; i < head; i++)
            out[i] = p[i];
        for (i = 0; i < tail; i++)
            out[head + i] = q[i];
    }
    return head + tail;
}

/* FNV-1a of those bytes; half 0 or 1 of the 64 bits. */
TB_API(tb_hash) uint32_t tb_hash(tb_sim_t *m, int32_t review, int32_t half)
{
    const tb_state_t *s = which(m, review);
    const unsigned char *p = (const unsigned char *)s, *q = (const unsigned char *)&s->ctrl.int_d;
    uint64_t h = 0xCBF29CE484222325ULL;
    uint32_t i;

    for (i = 0; i < __builtin_offsetof(tb_state_t, ctrl); i++)
        h = (h ^ p[i]) * 0x100000001B3ULL;
    for (i = 0; i < __builtin_offsetof(spade_ctrl_t, safety) + sizeof(spade_safety_t) - __builtin_offsetof(spade_ctrl_t, int_d); i++)
        h = (h ^ q[i]) * 0x100000001B3ULL;
    return (uint32_t)(half != 0 ? h >> 32 : h);
}

#if defined(__wasm__)
static tb_sim_t THE;
static double SHARED[4096]; /* for what tb_read and tb_export write */

TB_API(tb_instance) tb_sim_t *tb_instance(void) { return &THE; }
TB_API(tb_shared) double *tb_shared(void) { return SHARED; }
#else
/* ---- only for the measurements against the Python twin ---- */

/* The plant alone with recorded duties, gates and loads (criterion K1). Rows of 8 numbers. */
TB_API(tb_replay) void tb_replay(tb_sim_t *m, int32_t n, const double *duty, const int32_t *gates, const double *load, double *out)
{
    TB_STANDARD_MODE;
    tb_plant_t *p = &m->live.plant;
    int32_t i;

    for (i = 0; i < n; i++, out += 8) {
        p->load_cmd = load[i];
        tb_plant_step(&m->cfg.plant, p, i * m->cfg.plant.dt, duty + 3 * i, gates[i]);
        out[0] = p->i_d; out[1] = p->i_q; out[2] = p->omega; out[3] = p->theta;
        out[4] = p->t_w; out[5] = p->t_h; out[6] = p->v_dc; out[7] = p->meas_omega;
    }
}

TB_API(tb_replay_fault) void tb_replay_fault(tb_sim_t *m, int32_t kind, double severity, int32_t phase, double t_on)
{
    tb_plant_fault(&m->live.plant, t_on, kind, severity, phase);
}

/* The thermal network with a constant loss (criterion K6). */
TB_API(tb_heat) void tb_heat(tb_sim_t *m, int32_t n, double loss_w)
{
    TB_STANDARD_MODE;
    int32_t i;

    for (i = 0; i < n; i++)
        tb_plant_temperatures(&m->cfg.plant, &m->live.plant, loss_w);
}
#endif
