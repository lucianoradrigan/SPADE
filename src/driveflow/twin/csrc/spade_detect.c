#include <math.h>
#include "spade_detect.h"

#define PI_F 3.14159265358979f
#define TWO_PI_F 6.28318530717959f
#define INV_SQRT3_F 0.577350269189626f

#ifndef SPADE_SINCOSF
#define SPADE_SINCOSF(x, s, c) \
    do {                       \
        (s) = sinf(x);         \
        (c) = cosf(x);         \
    } while (0)
#endif

static float wrap_once(float x)
{
    if (x >= PI_F)
        return x - TWO_PI_F;
    return x < -PI_F ? x + TWO_PI_F : x;
}

static void clear(spade_resid_t *s)
{
    int32_t i, k;

    for (i = 0; i < SPADE_DET_SIGNALS; i++) {
        for (k = 0; k < SPADE_DET_COMPONENTS; k++)
            s->re[i][k] = s->im[i][k] = 0.0f;
        s->sq[i] = 0.0f;
    }
    for (k = 0; k < SPADE_DET_CONTEXT; k++)
        s->ctx[k] = 0.0f;
    s->count = 0;
}

void spade_resid_init(spade_resid_t *s)
{
    s->u_al[0] = s->u_al[1] = s->u_be[0] = s->u_be[1] = 0.0f;
    s->pred_d = s->pred_q = s->theta_prev = s->theta_m = 0.0f;
    s->started = 0;
    clear(s);
}

void spade_duty_to_ab(const spade_out_t *o, float v_dc, float *u_al, float *u_be)
{
    *u_al = v_dc * (2.0f * o->duty_a - o->duty_b - o->duty_c) * (1.0f / 3.0f);
    *u_be = v_dc * (o->duty_b - o->duty_c) * INV_SQRT3_F;
}

static void rate(const spade_det_cfg_t *c, float i_d, float i_q, float u_d, float u_q, float we, float *a, float *b)
{
    *a = (u_d - c->r_s * i_d + we * c->l_q * i_q) / c->l_d;
    *b = (u_q - c->r_s * i_q - we * (c->l_d * i_d + c->psi_p)) / c->l_q;
}

int32_t spade_resid_step(spade_resid_t *s, const spade_det_cfg_t *c, const spade_meas_t *m, float u_al, float u_be, float omega_ref, float i_d_ref, float i_q_ref, spade_window_t *w)
{
    float i_al = (2.0f * m->i_a - m->i_b - m->i_c) * (1.0f / 3.0f);
    float i_be = (m->i_b - m->i_c) * INV_SQRT3_F;
    float we = c->pole_pairs * m->omega_m, half = 0.5f * c->period_s;
    float sn, cs, i_d, i_q, u_d, u_q, a, b, a2, b2;
    int32_t i, k, closed = 0;

    SPADE_SINCOSF(m->theta_e, sn, cs);
    i_d = cs * i_al + sn * i_be;
    i_q = cs * i_be - sn * i_al;
    if (s->started != 0) {
        float r[SPADE_DET_SIGNALS], re[SPADE_DET_COMPONENTS], im[SPADE_DET_COMPONENTS];

        s->theta_m = wrap_once(s->theta_m + wrap_once(m->theta_e - s->theta_prev) / c->pole_pairs);
        r[0] = i_d - s->pred_d;
        r[1] = i_q - s->pred_q;
        r[2] = m->omega_m - omega_ref;
        re[0] = 1.0f;
        im[0] = 0.0f;
        re[1] = cs;
        im[1] = -sn;
        re[2] = cs * cs - sn * sn;
        im[2] = -2.0f * sn * cs;
        SPADE_SINCOSF(s->theta_m, sn, cs);
        re[3] = cs;
        im[3] = -sn;
        for (i = 0; i < SPADE_DET_SIGNALS; i++) {
            for (k = 0; k < SPADE_DET_COMPONENTS; k++) {
                s->re[i][k] += r[i] * re[k];
                s->im[i][k] += r[i] * im[k];
            }
            s->sq[i] += r[i] * r[i];
        }
        s->ctx[0] += m->omega_m;
        s->ctx[1] += i_d_ref;
        s->ctx[2] += i_q_ref;
        s->count += 1;
        if (s->count == SPADE_DET_WINDOW) {
            const float inv = 1.0f / (float)SPADE_DET_WINDOW;

            for (i = 0; i < SPADE_DET_SIGNALS; i++) {
                for (k = 0; k < SPADE_DET_COMPONENTS; k++) {
                    w->re[i][k] = s->re[i][k] * inv;
                    w->im[i][k] = s->im[i][k] * inv;
                }
                w->rms[i] = sqrtf(s->sq[i] * inv);
            }
            for (k = 0; k < SPADE_DET_CONTEXT; k++)
                w->ctx[k] = s->ctx[k] * inv;
            clear(s);
            closed = 1;
        }
    }
    s->theta_prev = m->theta_e;
    s->started = 1;

    /* nominal model, second order, with the voltage that acts from now to the next sample */
    SPADE_SINCOSF(m->theta_e + half * we, sn, cs);
    u_d = cs * s->u_al[1] + sn * s->u_be[1];
    u_q = cs * s->u_be[1] - sn * s->u_al[1];
    rate(c, i_d, i_q, u_d, u_q, we, &a, &b);
    rate(c, i_d + half * a, i_q + half * b, u_d, u_q, we, &a2, &b2);
    s->pred_d = i_d + c->period_s * a2;
    s->pred_q = i_q + c->period_s * b2;
    s->u_al[1] = u_al;
    s->u_be[1] = u_be;
    return closed;
}

static void zero(spade_window_t *w)
{
    int32_t i, k;

    for (i = 0; i < SPADE_DET_SIGNALS; i++) {
        for (k = 0; k < SPADE_DET_COMPONENTS; k++)
            w->re[i][k] = w->im[i][k] = 0.0f;
        w->rms[i] = 0.0f;
    }
    for (k = 0; k < SPADE_DET_CONTEXT; k++)
        w->ctx[k] = 0.0f;
}

void spade_detect_init(spade_detector_t *d)
{
    int32_t i;

    zero(&d->first);
    zero(&d->rest);
    for (i = 0; i < SPADE_DET_SIGNALS; i++)
        d->sigma[i] = 0.0f;
    d->seen = 0;
}

static void reference(spade_detector_t *d, const spade_window_t *w)
{
    const float n = (float)SPADE_DET_REFERENCE;
    int32_t i, k;

    for (i = 0; i < SPADE_DET_SIGNALS; i++) {
        for (k = 0; k < SPADE_DET_COMPONENTS; k++) {
            d->rest.re[i][k] += (w->re[i][k] - d->first.re[i][k]) / n;
            d->rest.im[i][k] += (w->im[i][k] - d->first.im[i][k]) / n;
        }
        d->rest.rms[i] += (w->rms[i] - d->first.rms[i]) / n;
    }
    for (k = 0; k < SPADE_DET_CONTEXT; k++)
        d->rest.ctx[k] += (w->ctx[k] - d->first.ctx[k]) / n;
}

/* Noise of a window's mean: sqrt(rms^2 - mean^2) as a product, so that a large mean does not cancel it. */
static float noise(const spade_detector_t *d, int32_t i)
{
    float side = d->first.re[i][0] < 0.0f ? -1.0f : 1.0f;
    float less = (d->first.rms[i] - side * d->first.re[i][0]) + (d->rest.rms[i] - side * d->rest.re[i][0]);
    float more = (d->first.rms[i] + side * d->first.re[i][0]) + (d->rest.rms[i] + side * d->rest.re[i][0]);
    float v = less * more;

    return sqrtf((v > 1e-12f ? v : 1e-12f) / (float)SPADE_DET_WINDOW);
}

void spade_detect_context(const spade_detector_t *d, float *ctx)
{
    int32_t k;

    for (k = 0; k < SPADE_DET_CONTEXT; k++)
        ctx[k] = d->first.ctx[k] + d->rest.ctx[k];
}

int32_t spade_detect_features(spade_detector_t *d, const spade_window_t *w, float *z)
{
    int32_t scored, used, pass, i, k, j, f = 0;

    d->seen += 1;
    if (d->seen <= SPADE_DET_SETTLE)
        return 0;
    if (d->seen == SPADE_DET_SETTLE + 1)
        d->first = *w;
    scored = d->seen - SPADE_DET_SETTLE - SPADE_DET_REFERENCE;
    if (scored <= 0) {
        reference(d, w);
        if (scored == 0)
            for (i = 0; i < SPADE_DET_SIGNALS; i++)
                d->sigma[i] = noise(d, i);
        return 0;
    }
    d->ring[(scored - 1) % SPADE_DET_HISTORY] = *w;
    used = scored < SPADE_DET_HISTORY ? scored : SPADE_DET_HISTORY;
    for (pass = 0; pass < 2; pass++) { /* this window, then the mean of the last ones */
        int32_t n = pass == 0 ? 1 : used;
        float gain = sqrtf((float)n), count = (float)n;

        for (i = 0; i < SPADE_DET_SIGNALS; i++) {
            for (k = 0; k <= SPADE_DET_COMPONENTS; k++, f++) {
                float x = 0.0f, y = 0.0f;

                for (j = 0; j < n; j++) {
                    const spade_window_t *r = pass == 0 ? w : &d->ring[j];

                    if (k < SPADE_DET_COMPONENTS) {
                        x += r->re[i][k] - d->first.re[i][k];
                        y += r->im[i][k] - d->first.im[i][k];
                    } else {
                        x += r->rms[i] - d->first.rms[i];
                    }
                }
                if (k < SPADE_DET_COMPONENTS) {
                    x = x / count - d->rest.re[i][k];
                    y = y / count - d->rest.im[i][k];
                } else {
                    x = x / count - d->rest.rms[i];
                }
                z[f] = gain * sqrtf(x * x + y * y) / d->sigma[i];
            }
        }
    }
    return 1;
}

float spade_detect_thresholds(const spade_det_cfg_t *c, const float *z)
{
    float worst = 0.0f;
    int32_t f;

    for (f = 0; f < SPADE_DET_FEATURES; f++) {
        float v = z[f] / c->limits[f];

        if (v > worst)
            worst = v;
    }
    return worst;
}
