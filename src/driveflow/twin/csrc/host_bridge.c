/* host_bridge.c - batch entry points for ctypes on the PC. Not part of the firmware core. */
#include "spade_ctrl.h"
#include "spade_detect.h"
#include "spade_link.h"

#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

API int32_t spade_abi(void) { return SPADE_ABI_VERSION; }
API int32_t spade_sizeof_ctrl(void) { return (int32_t)sizeof(spade_ctrl_t); }
API int32_t spade_sizeof_params(void) { return (int32_t)sizeof(spade_params_t); }
API int32_t spade_sizeof_resid(void) { return (int32_t)sizeof(spade_resid_t); }
API int32_t spade_sizeof_detector(void) { return (int32_t)sizeof(spade_detector_t); }
API int32_t spade_sizeof_link_rx(void) { return (int32_t)sizeof(spade_link_rx_t); }
API int32_t spade_build_mode(void) { return SPADE_BUILD_MODE; }

API void spade_batch_init(spade_ctrl_t *c, int32_t n, const spade_params_t *p)
{
    int32_t i;

    for (i = 0; i < n; i++)
        spade_ctrl_init(&c[i], p);
}

/* refs: n speed references, or 2n (i_d, i_q) pairs when current_mode is not 0. */
API void spade_batch_step(spade_ctrl_t *c, int32_t n, const spade_meas_t *m, const float *refs, int32_t current_mode, spade_out_t *o)
{
    int32_t i;

    for (i = 0; i < n; i++) {
        if (current_mode != 0)
            spade_ctrl_step_current(&c[i], &m[i], refs[2 * i], refs[2 * i + 1], &o[i]);
        else
            spade_ctrl_step(&c[i], &m[i], refs[i], &o[i]);
    }
}

/* One controller over a recorded sequence of n samples. */
API void spade_replay(spade_ctrl_t *c, int32_t n, const spade_meas_t *m, const float *omega_ref, spade_out_t *o)
{
    int32_t i;

    for (i = 0; i < n; i++)
        spade_ctrl_step(c, &m[i], omega_ref[i], &o[i]);
}

API void spade_est_replay(int32_t n, const float *theta, float omega0, const spade_params_t *p, float *omega)
{
    spade_speed_est_t e;
    int32_t i;

    spade_speed_est_init(&e, theta[0], omega0, p);
    for (i = 0; i < n; i++)
        omega[i] = spade_speed_est_step(&e, theta[i], p);
}
