/*
 * testbench_math.h - sin, cos, exp and log1p of the test bench, the same code on the PC and in WebAssembly.
 *
 * Two compilers give the same bits only when nothing comes from libm: that is why these exist. sqrt, floor and
 * rint are single instructions of both processors and are rounded exactly. Build with -ffp-contract=off.
 */
#ifndef TESTBENCH_MATH_H
#define TESTBENCH_MATH_H

#include <stdint.h>

#define TB_PI 3.14159265358979323846
#define TB_TWO_PI 6.28318530717958647693
#define TB_SQRT3 1.73205080756887729353
#define TB_SQRT3_2 0.86602540378443864676

#define tb_sqrt __builtin_sqrt
#define tb_floor __builtin_floor
#define tb_rint __builtin_rint
#define tb_fabs __builtin_fabs

/* On [-pi/4, pi/4]: the minimax polynomials of fdlibm (Sun Microsystems, freely distributable). */
static inline double tb_kernel_sin(double x)
{
    double z = x * x;

    return x + x * z * (-1.66666666666666324348e-01 + z * (8.33333333332248946124e-03 + z * (-1.98412698298579493134e-04 +
           z * (2.75573137070700676789e-06 + z * (-2.50507602534068634195e-08 + z * 1.58969099521155010221e-10)))));
}

static inline double tb_kernel_cos(double x)
{
    double z = x * x;

    return 1.0 - 0.5 * z + z * z * (4.16666666666666019037e-02 + z * (-1.38888888888741095749e-03 + z * (2.48015872894767294178e-05 +
           z * (-2.75573143513906633035e-07 + z * (2.08757232129817482790e-09 + z * -1.13596475577881948265e-11)))));
}

/* The arguments of the bench stay within a few turns: two pieces of pi/2 are enough. */
static inline void tb_sincos(double x, double *s, double *c)
{
    double q = x * 0.63661977236758134308;
    int32_t n = (int32_t)(q < 0.0 ? q - 0.5 : q + 0.5);
    double r = (x - n * 1.57079632673412561417e+00) - n * 6.07710050650619224932e-11;
    double a = tb_kernel_sin(r), b = tb_kernel_cos(r);

    switch (n & 3) {
    case 0: *s = a; *c = b; break;
    case 1: *s = b; *c = -a; break;
    case 2: *s = -a; *c = -b; break;
    default: *s = -b; *c = a;
    }
}

static inline double tb_exp(double x)
{
    union { double d; uint64_t u; } scale;
    double k, r, sum = 1.0;
    int32_t i;

    if (x > 709.0)
        x = 709.0;
    if (x < -708.0)
        return 0.0;
    k = tb_rint(x * 1.44269504088896340736);
    r = (x - k * 6.93147180369123816490e-01) - k * 1.90821492927058770002e-10;
    for (i = 13; i > 0; i--)                       /* |r| <= 0.35: the remainder is under 1e-17 */
        sum = 1.0 + r * sum / (double)i;
    scale.u = (uint64_t)((int64_t)k + 1023) << 52;
    return sum * scale.d;
}

/* log(1 + x) for x >= 0, the only use: 2 atanh((m - 1) / (m + 1)) after taking the exponent out. */
static inline double tb_log1p(double x)
{
    union { double d; uint64_t u; } v;
    double s, z, sum = 0.0, k;
    int32_t i;

    if (x < 1e-5)
        return x - 0.5 * x * x + x * x * x / 3.0;
    v.d = 1.0 + x;
    k = (double)((int64_t)(v.u >> 52) - 1023);
    v.u = (v.u & 0xFFFFFFFFFFFFFULL) | 0x3FF0000000000000ULL;
    if (v.d > 1.41421356237309504880) {
        v.d *= 0.5;
        k += 1.0;
    }
    s = (v.d - 1.0) / (v.d + 1.0);
    z = s * s;
    for (i = 25; i > 0; i -= 2)
        sum = sum * z + 1.0 / (double)i;
    return 2.0 * s * sum + k * 6.93147180559945309417e-01;
}

static inline double tb_clip(double x, double lo, double hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

/* To [-pi, pi). */
static inline double tb_wrap(double x)
{
    return x - TB_TWO_PI * tb_floor((x + TB_PI) / TB_TWO_PI);
}

#endif
