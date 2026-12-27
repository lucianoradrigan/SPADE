/* Stands for <math.h> when the controller sources of twin/csrc are built into the test bench. The sources are
 * not edited: they ask for sinf through SPADE_SINCOSF and for the rest through these names. */
#ifndef TESTBENCH_SHIM_MATH_H
#define TESTBENCH_SHIM_MATH_H

#include "testbench_math.h"

#define sqrt __builtin_sqrt
#define sqrtf __builtin_sqrtf
#define fabsf __builtin_fabsf
#define SPADE_SINCOSF(x, s, c)                \
    do {                                      \
        double s_, c_;                        \
        tb_sincos((double)(x), &s_, &c_);     \
        (s) = (float)s_;                      \
        (c) = (float)c_;                      \
    } while (0)

static inline float expf(float x) { return (float)tb_exp((double)x); }
static inline float log1pf(float x) { return (float)tb_log1p((double)x); }
float powf(float x, float y); /* named by a function of spade_nn.c that nothing here calls */

#endif
