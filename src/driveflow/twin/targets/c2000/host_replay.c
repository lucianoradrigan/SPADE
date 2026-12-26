/* host_replay.c - the replay of main_replay.c on the PC. Prints the largest error in duty. */
#include <math.h>
#include <stdio.h>
#include "spade_params.h"
#include "test_vectors.h"

int main(void)
{
    static spade_ctrl_t c;
    float worst = 0.0f;
    long k, wrong = 0;

    spade_ctrl_init(&c, &spade_params);
    for (k = 0; k < SPADE_TEST_STEPS; k++) {
        const spade_out_t *e = &spade_test_expected[k];
        spade_out_t o;
        float d;

        spade_ctrl_step(&c, &spade_test_meas[k], spade_test_ref[k], &o);
        d = fmaxf(fabsf(o.duty_a - e->duty_a), fmaxf(fabsf(o.duty_b - e->duty_b), fabsf(o.duty_c - e->duty_c)));
        worst = fmaxf(worst, d);
        wrong += o.enable != e->enable;
    }
    printf("artifact=%s steps=%ld max_duty_error=%.3e enable_mismatches=%ld mode=%d\n", SPADE_ARTIFACT_ID, (long)SPADE_TEST_STEPS, (double)worst, wrong, SPADE_BUILD_MODE);
    return worst > 1e-5f || wrong != 0;
}
