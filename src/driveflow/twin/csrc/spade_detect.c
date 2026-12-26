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

int32_t spade_resid_step(spade_resid_t *s, const spade_det_cfg_t *c, const spade_meas_t *m, float u_al, float u_be, float omega_ref, spade_window_t *w)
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

void spade_detect_init(spade_detector_t *d)
{
    int32_t i, k;

    for (i = 0; i < SPADE_DET_SIGNALS; i++) {
        for (k = 0; k < SPADE_DET_COMPONENTS; k++)
            d->ref.re[i][k] = d->ref.im[i][k] = 0.0f;
        d->ref.rms[i] = d->sigma[i] = 0.0f;
    }
    d->seen = 0;
}

float spade_detect_window(spade_detector_t *d, const spade_det_cfg_t *c, const spade_window_t *w)
{
    const float share = 1.0f / (float)SPADE_DET_REFERENCE;
    float worst = 0.0f;
    int32_t scored, used, pass, i, k, j, f = 0;

    d->seen += 1;
    if (d->seen <= SPADE_DET_SETTLE)
        return -1.0f;
    scored = d->seen - SPADE_DET_SETTLE - SPADE_DET_REFERENCE;
    if (scored <= 0) {
        for (i = 0; i < SPADE_DET_SIGNALS; i++) {
            for (k = 0; k < SPADE_DET_COMPONENTS; k++) {
                d->ref.re[i][k] += share * w->re[i][k];
                d->ref.im[i][k] += share * w->im[i][k];
            }
            d->ref.rms[i] += share * w->rms[i];
        }
        if (scored == 0) {
            for (i = 0; i < SPADE_DET_SIGNALS; i++) {
                float v = d->ref.rms[i] * d->ref.rms[i] - d->ref.re[i][0] * d->ref.re[i][0];

                d->sigma[i] = sqrtf((v > 1e-12f ? v : 1e-12f) / (float)SPADE_DET_WINDOW);
            }
        }
        return -1.0f;
    }
    d->ring[(scored - 1) % SPADE_DET_HISTORY] = *w;
    used = scored < SPADE_DET_HISTORY ? scored : SPADE_DET_HISTORY;
    for (pass = 0; pass < 2; pass++) { /* this window, then the mean of the last ones */
        int32_t n = pass == 0 ? 1 : used;
        float gain = sqrtf((float)n), inv = 1.0f / (float)n;

        for (i = 0; i < SPADE_DET_SIGNALS; i++) {
            for (k = 0; k <= SPADE_DET_COMPONENTS; k++, f++) {
                float x = 0.0f, y = 0.0f, z;

                for (j = 0; j < n; j++) {
                    const spade_window_t *r = pass == 0 ? w : &d->ring[j];

                    if (k < SPADE_DET_COMPONENTS) {
                        x += r->re[i][k];
                        y += r->im[i][k];
                    } else {
                        x += r->rms[i];
                    }
                }
                if (k < SPADE_DET_COMPONENTS) {
                    x = x * inv - d->ref.re[i][k];
                    y = y * inv - d->ref.im[i][k];
                } else {
                    x = x * inv - d->ref.rms[i];
                }
                z = gain * sqrtf(x * x + y * y) / d->sigma[i] / c->limits[f];
                if (z > worst)
                    worst = z;
            }
        }
    }
    return worst;
}
