/*
 * testbench_boards.c - what the ESP32-S3 and the Raspberry Pi 5 do around the C2000, only to simulate.
 * With TB_ONE_BOARD the same tasks run on the chip of the control, at the same periods and with no link between them.
 *
 * It repeats the schedulers of targets/esp32s3/main/main.c and targets/rpi5/supervisor.py in the order of sil.py.
 * The accumulator, the detector with its network and the framing are the real files of twin/csrc.
 */
#include "testbench_run.h"

#define REFERENCE_PERIODS 10  /* 1 ms */
#define SUPERVISOR_PERIODS 100 /* 10 ms */
#define DETECTOR_PERIODS 1000 /* 100 ms */
#define SLOPE_PER_MS 0.5
#define RPI_TIMEOUT_MS 200
#define ALARM_WINDOWS 3 /* in a row: one window in 160 is over the limit in a healthy machine */
#define EPS_T 1e-12

static void channel_init(tb_channel_t *q)
{
    int32_t i;

    for (i = 0; i < TB_QUEUE; i++)
        q->n[i] = 0;
    q->sent = q->lost = 0;
}

static void channel_send(const tb_cfg_t *c, tb_channel_t *q, uint64_t *rng, int32_t up, double t, const uint16_t *octets, int32_t n)
{
    int32_t i, k;

    q->sent += 1;
    if (up == 0 || tb_uniform(rng) < c->link_loss) {
        q->lost += 1;
        return;
    }
    for (i = 0; i < TB_QUEUE && q->n[i] != 0; i++) {
    }
    if (i == TB_QUEUE) {
        q->lost += 1;
        return;
    }
    for (k = 0; k < n; k++)
        q->octets[i][k] = octets[k];
    if (tb_uniform(rng) < c->link_corrupt) {
        k = (int32_t)(tb_uniform(rng) * n);
        q->octets[i][k] = (uint16_t)(q->octets[i][k] ^ (1U << (int32_t)(tb_uniform(rng) * 8.0)));
    }
    q->n[i] = n;
    q->at[i] = t + c->link_delay_s + tb_uniform(rng) * c->link_jitter_s;
}

/* The oldest message that has arrived, or -1. */
static int32_t arrived(const double *at, const int32_t *used, double t)
{
    int32_t i, best = -1;

    for (i = 0; i < TB_QUEUE; i++)
        if (used[i] != 0 && at[i] <= t + EPS_T && (best < 0 || at[i] < at[best]))
            best = i;
    return best;
}

static void number_send(const tb_cfg_t *c, tb_numbers_t *q, uint64_t *rng, int32_t up, double t, double value)
{
    int32_t i;

    q->sent += 1;
    if (up == 0 || tb_uniform(rng) < c->up_loss) {
        q->lost += 1;
        return;
    }
    for (i = 0; i < TB_QUEUE && q->used[i] != 0; i++) {
    }
    if (i == TB_QUEUE) {
        q->lost += 1;
        return;
    }
    q->used[i] = 1;
    q->value[i] = value;
    q->at[i] = t + c->up_delay_s + tb_uniform(rng) * c->up_jitter_s;
}

void tb_detector_restart(tb_boards_t *b, int32_t state)
{
    spade_detect_init(&b->det);
    b->score = b->thresholds = -1.0f;
    b->from_network = b->over_in_a_row = 0;
    b->det_state = state;
}

void tb_boards_init(const tb_cfg_t *c, tb_boards_t *b)
{
    int32_t i;

    channel_init(&b->down);
    channel_init(&b->up);
    for (i = 0; i < TB_QUEUE; i++)
        b->rpi_down.used[i] = b->rpi_up.used[i] = 0;
    spade_link_rx_init(&b->rx_c2000);
    spade_link_rx_init(&b->rx_esp);
    spade_resid_init(&b->resid);
    b->rng = c->seed ^ 0x5350414445ULL; /* its own stream: the links do not change the noise of the sensors */
    b->link_up = b->rpi_up_ok = 1;
    tb_detector_restart(b, c->topology < 2 ? TB_DET_NO_BOARD : (c->detector != 0 ? TB_DET_CHANGING : TB_DET_NOT_FITTED));
}

/* JerkLimitedSpeed.step of supervisor.py */
static double trajectory(const tb_cfg_t *c, tb_boards_t *b, double target)
{
    const double dt = SUPERVISOR_PERIODS * c->plant.dt;
    double dj = c->rpi_jerk * dt, e, want, top;

    target = tb_clip(target, -c->rpi_speed_max, c->rpi_speed_max);
    if (tb_fabs(target - b->rpi_w) <= dj * dt && tb_fabs(b->rpi_a) <= dj) {
        b->rpi_w = target;
        b->rpi_a = 0.0;
        return b->rpi_w;
    }
    e = target - b->rpi_w - 0.5 * b->rpi_a * tb_fabs(b->rpi_a) / c->rpi_jerk - 0.5 * b->rpi_a * dt;
    top = tb_fabs(e) / dt;
    want = (e > 0.0 ? 1.0 : (e < 0.0 ? -1.0 : 0.0)) * (c->rpi_accel < top ? c->rpi_accel : top);
    b->rpi_a += tb_clip(want - b->rpi_a, -dj, dj);
    b->rpi_w += b->rpi_a * dt;
    return b->rpi_w;
}

static void detector_task(const tb_cfg_t *c, tb_boards_t *b, const tb_plant_t *p)
{
    int32_t i;

    for (i = 0; i < b->windows; i++) {
        const spade_window_t *w = (const spade_window_t *)(const void *)b->window[i];

        if (c->detector == 1 && b->det_state >= TB_DET_REFERENCE) {
            double speed = tb_fabs((double)w->ctx[0]), iq = tb_fabs((double)w->ctx[2]), more = b->det_state == TB_DET_OUTSIDE ? 1.2 : 1.0;

            if (speed < c->det_speed_min || speed > c->det_speed_max || iq < more * c->det_iq_min) {
                if (b->det_state != TB_DET_OUTSIDE)
                    tb_detector_restart(b, TB_DET_OUTSIDE);
                continue;
            }
            if (b->det_state == TB_DET_OUTSIDE)
                tb_detector_restart(b, TB_DET_REFERENCE);
        }
        if (b->det_state != TB_DET_REFERENCE && b->det_state != TB_DET_WATCHING)
            continue; /* the point is changing: the detector was never measured there */
        spade_detect_run(&b->det, &c->det, &c->net, w, &b->verdict);
        if (b->verdict.score < 0.0f)
            continue;
        if (b->det_state == TB_DET_REFERENCE) {
            b->det_state = TB_DET_WATCHING;
            b->det_temp = p->meas_temp;
        }
        b->score = b->verdict.score;
        b->thresholds = b->verdict.thresholds;
        b->from_network = b->verdict.network;
        b->windows_scored += 1;
        b->windows_over += b->score > 1.0f ? 1 : 0;
        b->over_in_a_row = b->score > 1.0f ? b->over_in_a_row + 1 : 0;
        if (b->over_in_a_row >= ALARM_WINDOWS)
            b->det_alarm = 1;
    }
    b->windows = 0;
    b->runs_detector += 1;
    /* the healthy reference holds for one temperature: a machine that has warmed up needs a new one */
    if (b->det_state == TB_DET_WATCHING && b->over_in_a_row == 0 && c->det_renew_c > 0.0 && tb_fabs(p->meas_temp - b->det_temp) > c->det_renew_c)
        tb_detector_restart(b, TB_DET_REFERENCE);
}

float tb_boards_before(const tb_cfg_t *c, tb_boards_t *b, const tb_plant_t *p, int32_t k, double target, uint32_t *flags)
{
    double t = k * c->plant.dt;
    int32_t i, j, fresh = 0;

    if (c->topology < 2) {
        *flags = 0U;
        return (float)target;
    }
    if (c->topology == TB_ONE_BOARD) {
        if (k % DETECTOR_PERIODS == 0 && k != 0)
            detector_task(c, b, p);
        if (k % REFERENCE_PERIODS == 0) {
            b->esp_request = target;
            b->esp_ref += tb_clip(b->esp_request - b->esp_ref, -SLOPE_PER_MS, SLOPE_PER_MS);
            b->link_ref = (float)b->esp_ref;
            b->runs_reference += 1;
        }
        *flags = 0U;
        return b->link_ref;
    }
    while ((i = arrived(b->down.at, b->down.n, t)) >= 0) {
        for (j = 0; j < b->down.n[i]; j++)
            if (spade_link_rx(&b->rx_c2000, b->down.octets[i][j]) != 0 && b->rx_c2000.type == SPADE_LINK_REFERENCE) {
                b->link_ref = b->rx_c2000.payload[0];
                fresh = 1;
            }
        b->down.n[i] = 0;
    }
    b->late_ref = fresh != 0 ? 0 : b->late_ref + 1;
    if (k % DETECTOR_PERIODS == 0 && k != 0)
        detector_task(c, b, p);
    if (k % REFERENCE_PERIODS == 0) {
        uint16_t frame[SPADE_LINK_OVERHEAD + 4];
        float value;

        while ((i = arrived(b->up.at, b->up.n, t)) >= 0) {
            for (j = 0; j < b->up.n[i]; j++)
                if (spade_link_rx(&b->rx_esp, b->up.octets[i][j]) != 0 && b->rx_esp.type == SPADE_LINK_WINDOW && b->windows < 2) {
                    int32_t f;

                    for (f = 0; f < SPADE_WINDOW_FLOATS; f++)
                        b->window[b->windows][f] = b->rx_esp.payload[f];
                    b->windows += 1;
                }
            b->up.n[i] = 0;
        }
        if (c->topology == 3) {
            b->esp_age += 1;
            while ((i = arrived(b->rpi_down.at, b->rpi_down.used, t)) >= 0) {
                b->esp_request = b->rpi_down.value[i];
                b->rpi_down.used[i] = 0;
                b->esp_age = 0;
            }
            if (b->esp_age > RPI_TIMEOUT_MS)
                b->esp_request = 0.0;
        } else {
            b->esp_request = target;
        }
        b->esp_ref += tb_clip(b->esp_request - b->esp_ref, -SLOPE_PER_MS, SLOPE_PER_MS);
        value = (float)b->esp_ref;
        j = spade_link_encode(SPADE_LINK_REFERENCE, (uint16_t)(b->sequence & 0xFF), &value, 1, frame);
        b->sequence += 1;
        channel_send(c, &b->down, &b->rng, b->link_up, t, frame, j);
        b->runs_reference += 1;
    }
    if (c->topology == 3 && k % SUPERVISOR_PERIODS == 0) {
        while ((i = arrived(b->rpi_up.at, b->rpi_up.used, t)) >= 0) {
            if (b->runs_rpi % 10 == 0) { /* one sample every 100 ms, as the monitor keeps */
                j = b->trend_n % TB_TREND;
                b->trend_temp[j] = (float)b->rpi_up.value[i];
                b->trend_score[j] = b->score;
                b->trend_n += 1;
            }
            b->rpi_up.used[i] = 0;
        }
        number_send(c, &b->rpi_down, &b->rng, b->rpi_up_ok, t, trajectory(c, b, target));
        number_send(c, &b->rpi_up, &b->rng, b->rpi_up_ok, t, p->meas_temp);
        b->runs_rpi += 1;
    }
    *flags = SPADE_FLAG_LINK_USED | (fresh != 0 ? SPADE_FLAG_LINK_FRESH : 0U);
    return b->link_ref;
}

void tb_boards_after(const tb_cfg_t *c, tb_boards_t *b, const tb_state_t *s, int32_t k, float reference)
{
    spade_window_t w;
    uint16_t frame[SPADE_LINK_MAX_OCTETS];
    float u_al, u_be;

    b->runs_c2000 += 1;
    if (c->detector == 0)
        return;
    spade_duty_to_ab(&s->out, s->meas.v_dc, &u_al, &u_be);
    if (spade_resid_step(&b->resid, &c->det, &s->meas, u_al, u_be, reference, s->ctrl.i_d_ref, s->ctrl.i_q_ref, &w) != 0 && c->topology >= 2) {
        if (c->topology == TB_ONE_BOARD) { /* in the same memory: it neither waits nor gets lost */
            if (b->windows < 2) {
                const float *from = (const float *)(const void *)&w;
                int32_t i;

                for (i = 0; i < SPADE_WINDOW_FLOATS; i++)
                    b->window[b->windows][i] = from[i];
                b->windows += 1;
            }
            return;
        }
        int32_t n = spade_link_encode(SPADE_LINK_WINDOW, (uint16_t)(k & 0xFF), (const float *)(const void *)&w, SPADE_WINDOW_FLOATS, frame);

        channel_send(c, &b->up, &b->rng, b->link_up, k * c->plant.dt, frame, n);
    }
}
