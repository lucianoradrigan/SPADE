/*
 * spade_detect.h - residual anomaly detector (driveflow/twin/train/detector.py in float32).
 *
 * spade_resid_step() runs once per control period next to the current loop and closes a window every
 * 100 ms; spade_detect_window() runs in the board that watches (ESP32-S3 in T2 and T3). Its output is a
 * suggestion that needs verification: it is not connected to any trip.
 */
#ifndef SPADE_DETECT_H
#define SPADE_DETECT_H

#include "spade_ctrl.h"

#define SPADE_DET_WINDOW 1000
#define SPADE_DET_SETTLE 3
#define SPADE_DET_REFERENCE 5
#define SPADE_DET_HISTORY 5
#define SPADE_DET_SIGNALS 3    /* r_d, r_q, speed error */
#define SPADE_DET_COMPONENTS 4 /* mean, 1x and 2x electrical, 1x mechanical */
#define SPADE_DET_CONTEXT 3    /* mean speed, i_d and i_q references of the window */
#define SPADE_DET_FEATURES 30
#define SPADE_WINDOW_FLOATS 30

typedef struct {
    float r_s, l_d, l_q, psi_p, pole_pairs, period_s;
    float limits[SPADE_DET_FEATURES];
} spade_det_cfg_t;

typedef struct {
    float re[SPADE_DET_SIGNALS][SPADE_DET_COMPONENTS];
    float im[SPADE_DET_SIGNALS][SPADE_DET_COMPONENTS];
    float rms[SPADE_DET_SIGNALS];
    float ctx[SPADE_DET_CONTEXT];
} spade_window_t;

typedef struct {
    float u_al[2], u_be[2]; /* commanded one period ago (acts now) and just now */
    float pred_d, pred_q, theta_prev, theta_m;
    float re[SPADE_DET_SIGNALS][SPADE_DET_COMPONENTS];
    float im[SPADE_DET_SIGNALS][SPADE_DET_COMPONENTS];
    float sq[SPADE_DET_SIGNALS];
    float ctx[SPADE_DET_CONTEXT];
    int32_t started, count;
} spade_resid_t;

typedef struct {
    /* the healthy reference is first + rest: only small differences are rounded, never a large mean */
    spade_window_t first, rest;
    spade_window_t ring[SPADE_DET_HISTORY];
    float sigma[SPADE_DET_SIGNALS];
    int32_t seen; /* windows received */
} spade_detector_t;

void spade_resid_init(spade_resid_t *s);
/* (u_al, u_be) is the voltage just computed for this sample, with the current references it follows. Returns 1 when *w holds a new window. */
int32_t spade_resid_step(spade_resid_t *s, const spade_det_cfg_t *c, const spade_meas_t *m, float u_al, float u_be, float omega_ref, float i_d_ref, float i_q_ref, spade_window_t *w);
/* Voltage vector of three duties, for the call above. */
void spade_duty_to_ab(const spade_out_t *o, float v_dc, float *u_al, float *u_be);

void spade_detect_init(spade_detector_t *d);
/* The features of one more window: 1 when z holds them, 0 while the machine's own reference is incomplete. */
int32_t spade_detect_features(spade_detector_t *d, const spade_window_t *w, float *z);
/* Operating point of the healthy reference: mean speed, i_d and i_q references. */
void spade_detect_context(const spade_detector_t *d, float *ctx);
/* Largest feature over its limit: above 1 is an alarm. */
float spade_detect_thresholds(const spade_det_cfg_t *c, const float *z);

#endif
