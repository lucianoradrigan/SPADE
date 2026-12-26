/* spade_safety.h - protections of the controller core. See spade_ctrl.h for states and trips.
 *
 * This is the software layer only. The power stage also needs a hardware trip (comparator to the
 * trip zone of the PWM) that works with the CPU stopped. */
#ifndef SPADE_SAFETY_H
#define SPADE_SAFETY_H

#include "spade_ctrl.h"

void spade_safety_init(spade_safety_t *s);

/* Checks one sample. Returns the speed reference the controller must follow: the given one inside the
 * limits, or the ramp to zero after a lost link. After a trip s->state is SPADE_STATE_TRIPPED. */
float spade_safety_step(spade_safety_t *s, const spade_limits_t *lim, const spade_meas_t *m, float omega_ref);

/* Value of spade_out_t.enable for the current state. */
uint32_t spade_safety_enable(const spade_safety_t *s, const spade_limits_t *lim);

int32_t spade_is_finite(float x);

#endif
