#include <math.h>
#include "spade_dnet.h"
#include "spade_nn.h"

float spade_dnet_score(const spade_dnet_t *n, const float *z, const float *context)
{
    float x[SPADE_DNET_IN], a[SPADE_DNET_H1], b[SPADE_DNET_H2], logit;
    int32_t i;

    for (i = 0; i < SPADE_DNET_IN; i++) {
        float v = i < SPADE_DET_FEATURES ? log1pf(z[i]) : context[i - SPADE_DET_FEATURES];

        x[i] = (v - n->mean[i]) * n->scale[i];
    }
    spade_dense(x, SPADE_DNET_IN, a, SPADE_DNET_H1, n->w1, n->b1);
    spade_relu(a, SPADE_DNET_H1, a);
    spade_dense(a, SPADE_DNET_H1, b, SPADE_DNET_H2, n->w2, n->b2);
    spade_relu(b, SPADE_DNET_H2, b);
    spade_dense(b, SPADE_DNET_H2, &logit, 1, n->w3, n->b3);
    return 2.0f / (1.0f + expf(n->threshold - logit));
}

void spade_detect_run(spade_detector_t *d, const spade_det_cfg_t *c, const spade_dnet_t *n, const spade_window_t *w, spade_verdict_t *v)
{
    float z[SPADE_DET_FEATURES], ctx[SPADE_DET_CONTEXT];

    v->network = 0;
    v->score = v->thresholds = -1.0f;
    if (spade_detect_features(d, w, z) == 0)
        return;
    v->score = v->thresholds = spade_detect_thresholds(c, z);
    if (n->enabled != 0) {
        float s;

        spade_detect_context(d, ctx);
        s = spade_dnet_score(n, z, ctx);
        if (s >= 0.0f && s <= 2.0f) { /* false for NaN: the backup answers */
            v->score = s;
            v->network = 1;
        }
    }
}
