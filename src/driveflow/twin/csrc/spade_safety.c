#include <math.h>
#include "spade_safety.h"

#define PI_F 3.14159265358979f
#define TWO_PI_F 6.28318530717959f

/* By the exponent bits: a comparison such as x != x may be removed by a relaxed floating-point mode. */
int32_t spade_is_finite(float x)
{
    union { float f; uint32_t u; } v;

    v.f = x;
    return (v.u & 0x7F800000UL) != 0x7F800000UL;
}

static void trip(spade_safety_t *s, uint32_t cause)
{
    if (s->trips == 0UL)
        s->first_trip = cause;
    s->trips |= cause;
    s->state = SPADE_STATE_TRIPPED;
}

void spade_safety_init(spade_safety_t *s)
{
    s->state = SPADE_STATE_DRY_RUN;
    s->trips = 0UL;
    s->first_trip = 0UL;
    s->frozen_theta = s->frozen_a = s->frozen_b = s->frozen_c = 0;
    s->last_theta = s->last_a = s->last_b = s->last_c = 0.0f;
    s->open_angle = s->open_skipped = 0.0f;
    s->open_sum_a = s->open_sum_b = s->open_sum_c = 0.0f;
    s->link_age = 0;
    s->link_lost = 0;
    s->link_ref = 0.0f;
    s->ramp_count = 0;
    s->bringup_count = 0;
    s->started = 0;
}

static int32_t frozen(int32_t count, float value, float last)
{
    return value == last ? count + 1 : 0;
}

/* A sensor that repeats exactly the same code for frozen_periods while the motor is asked to turn. */
static void check_frozen(spade_safety_t *s, const spade_limits_t *lim, const spade_meas_t *m, float omega_ref)
{
    s->frozen_theta = frozen(s->frozen_theta, m->theta_e, s->last_theta);
    s->frozen_a = frozen(s->frozen_a, m->i_a, s->last_a);
    s->frozen_b = frozen(s->frozen_b, m->i_b, s->last_b);
    s->frozen_c = frozen(s->frozen_c, m->i_c, s->last_c);
    if (fabsf(omega_ref) < lim->frozen_omega_min) {
        s->frozen_theta = s->frozen_a = s->frozen_b = s->frozen_c = 0;
        return;
    }
    if (s->frozen_theta >= lim->frozen_periods || s->frozen_a >= lim->frozen_periods ||
        s->frozen_b >= lim->frozen_periods || s->frozen_c >= lim->frozen_periods)
        trip(s, SPADE_TRIP_FROZEN_SENSOR);
}

/* Share of the current modulus each phase carries, averaged over half an electrical turn of ANGLE, so
 * neither the amplitude nor the speed profile biases it: 2/pi in a healthy phase, near 0 in an open one. */
static void check_open_phase(spade_safety_t *s, const spade_limits_t *lim, const spade_meas_t *m)
{
    float alpha = (2.0f * m->i_a - m->i_b - m->i_c) * (1.0f / 3.0f);
    float beta = (m->i_b - m->i_c) * 0.577350269189626f;
    float modulus = sqrtf(alpha * alpha + beta * beta);
    float turn = fabsf(m->theta_e - s->last_theta);

    if (turn > PI_F)
        turn = TWO_PI_F - turn;
    if (modulus < lim->open_i_min) {
        s->open_skipped += turn;
    } else {
        float w = turn / modulus;

        s->open_angle += turn;
        s->open_sum_a += w * fabsf(m->i_a);
        s->open_sum_b += w * fabsf(m->i_b);
        s->open_sum_c += w * fabsf(m->i_c);
    }
    if (s->open_angle >= PI_F) {
        float limit = lim->open_ratio * s->open_angle;

        if (s->open_sum_a < limit || s->open_sum_b < limit || s->open_sum_c < limit)
            trip(s, SPADE_TRIP_OPEN_PHASE);
    }
    if (s->open_angle >= PI_F || s->open_skipped > 0.5f * PI_F) {
        s->open_angle = s->open_skipped = 0.0f;
        s->open_sum_a = s->open_sum_b = s->open_sum_c = 0.0f;
    }
}

/* Link to an upper board: without a new reference for link_periods the motor is ramped to zero with this
 * board's own speed loop. The output is disabled when the motor stops or after ramp_periods, whatever
 * comes first. The loss is latched. */
static float check_link(spade_safety_t *s, const spade_limits_t *lim, const spade_meas_t *m, float omega_ref)
{
    if ((m->flags & SPADE_FLAG_LINK_USED) == 0UL)
        return omega_ref;
    s->link_age = (m->flags & SPADE_FLAG_LINK_FRESH) != 0UL ? 0 : s->link_age + 1;
    if (s->link_lost == 0) {
        if (s->link_age < lim->link_periods) {
            s->link_ref = omega_ref;
            return omega_ref;
        }
        s->link_lost = 1;
        s->link_ref = m->omega_m;
        if (s->trips == 0UL)
            s->first_trip = SPADE_TRIP_LINK;
        s->trips |= SPADE_TRIP_LINK;
    }
    if (s->link_ref > lim->ramp_step)
        s->link_ref -= lim->ramp_step;
    else if (s->link_ref < -lim->ramp_step)
        s->link_ref += lim->ramp_step;
    else
        s->link_ref = 0.0f;
    s->ramp_count += 1;
    if ((s->link_ref == 0.0f && fabsf(m->omega_m) < lim->omega_stop) || s->ramp_count > lim->ramp_periods)
        s->state = SPADE_STATE_TRIPPED;
    return s->link_ref;
}

float spade_safety_step(spade_safety_t *s, const spade_limits_t *lim, const spade_meas_t *m, float omega_ref)
{
    int32_t has_temp = (m->flags & SPADE_FLAG_NO_TEMP) == 0UL;

    if (s->state == SPADE_STATE_TRIPPED)
        return 0.0f;
    if (!(spade_is_finite(m->i_a) && spade_is_finite(m->i_b) && spade_is_finite(m->i_c) &&
          spade_is_finite(m->theta_e) && spade_is_finite(m->omega_m) && spade_is_finite(m->v_dc) &&
          (has_temp == 0 || spade_is_finite(m->temp_c)) && spade_is_finite(omega_ref))) {
        trip(s, SPADE_TRIP_NAN); /* and stop here: the other checks need numbers */
        return 0.0f;
    }
#if SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
    if (s->state != SPADE_STATE_SAFE_BRINGUP)
        omega_ref = 0.0f;
    else if (omega_ref > lim->bringup_omega_max)
        omega_ref = lim->bringup_omega_max;
    else if (omega_ref < -lim->bringup_omega_max)
        omega_ref = -lim->bringup_omega_max;
#endif
    if (omega_ref > lim->omega_ref_max)
        omega_ref = lim->omega_ref_max;
    else if (omega_ref < -lim->omega_ref_max)
        omega_ref = -lim->omega_ref_max;

    if (fabsf(m->i_a) > lim->i_trip || fabsf(m->i_b) > lim->i_trip || fabsf(m->i_c) > lim->i_trip)
        trip(s, SPADE_TRIP_OVERCURRENT);
    if (m->v_dc > lim->v_dc_max)
        trip(s, SPADE_TRIP_OVERVOLTAGE);
    if (m->v_dc < lim->v_dc_min)
        trip(s, SPADE_TRIP_UNDERVOLTAGE);
    if (fabsf(m->omega_m) > lim->omega_trip)
        trip(s, SPADE_TRIP_OVERSPEED);
    if (has_temp != 0 && m->temp_c > lim->temp_trip)
        trip(s, SPADE_TRIP_OVERTEMP);
    if (fabsf(m->i_a + m->i_b + m->i_c) > lim->i_sum_trip)
        trip(s, SPADE_TRIP_CURRENT_SUM);
    if ((m->flags & SPADE_FLAG_OVERRUN) != 0UL)
        trip(s, SPADE_TRIP_OVERRUN);
    if ((m->flags & SPADE_FLAG_WATCHDOG) != 0UL)
        trip(s, SPADE_TRIP_WATCHDOG);
    if (s->started != 0) {
        check_frozen(s, lim, m, omega_ref);
        check_open_phase(s, lim, m);
    }
    omega_ref = check_link(s, lim, m, omega_ref);

    s->last_theta = m->theta_e;
    s->last_a = m->i_a;
    s->last_b = m->i_b;
    s->last_c = m->i_c;
    s->started = 1;

#if SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
    if (s->state == SPADE_STATE_DRY_RUN) {
        s->state = SPADE_STATE_ARMED;
    } else if (s->state == SPADE_STATE_ARMED && (m->flags & SPADE_FLAG_START) != 0UL) {
        s->state = SPADE_STATE_SAFE_BRINGUP;
        s->bringup_count = 0;
    } else if (s->state == SPADE_STATE_SAFE_BRINGUP) {
        s->bringup_count += 1;
        if (s->bringup_count > lim->bringup_periods)
            trip(s, SPADE_TRIP_TIME_LIMIT);
    }
#endif
    return omega_ref;
}

uint32_t spade_safety_enable(const spade_safety_t *s, const spade_limits_t *lim)
{
    if (s->state == SPADE_STATE_TRIPPED)
        return lim->safe_state_asc != 0 ? SPADE_OUT_ASC : 0UL;
#if SPADE_BUILD_MODE == SPADE_MODE_SAFE_BRINGUP
    if (s->state == SPADE_STATE_SAFE_BRINGUP)
        return SPADE_OUT_GATES | SPADE_OUT_VALID;
#endif
    return SPADE_OUT_VALID; /* computed, but the gates stay off */
}
