/*
 * spade_dnet.h - the detector with its network (driveflow/twin/train/detector.py, DetectorNet, in float32).
 *
 * It runs in the board that watches (ESP32-S3 in T2 and T3) and on the PC, every 100 ms. The C2000 does not
 * get this file: it runs only the accumulator of spade_detect.h. The output is a suggestion that needs
 * verification: it is not connected to any trip.
 */
#ifndef SPADE_DNET_H
#define SPADE_DNET_H

#include "spade_detect.h"

#define SPADE_DNET_IN (SPADE_DET_FEATURES + SPADE_DET_CONTEXT)
#define SPADE_DNET_H1 32
#define SPADE_DNET_H2 16

typedef struct {
    int32_t enabled; /* 0: this artifact has no network and the thresholds answer */
    float threshold;
    float mean[SPADE_DNET_IN], scale[SPADE_DNET_IN];
    float w1[SPADE_DNET_IN * SPADE_DNET_H1], b1[SPADE_DNET_H1];
    float w2[SPADE_DNET_H1 * SPADE_DNET_H2], b2[SPADE_DNET_H2];
    float w3[SPADE_DNET_H2], b3[1];
} spade_dnet_t;

typedef struct {
    float score;      /* the answer: above 1 is an alarm, -1 while the healthy reference is incomplete */
    float thresholds; /* the backup, in the same scale */
    int32_t network;  /* 1 when score comes from the network, 0 when it is the backup */
} spade_verdict_t;

/* 2 / (1 + e^-(logit - threshold)): 0 to 2, and 1 at the threshold. */
float spade_dnet_score(const spade_dnet_t *n, const float *z, const float *context);
void spade_detect_run(spade_detector_t *d, const spade_det_cfg_t *c, const spade_dnet_t *n, const spade_window_t *w, spade_verdict_t *v);

#endif
