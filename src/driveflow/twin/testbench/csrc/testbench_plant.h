/*
 * testbench_plant.h - driveflow/twin/plant/twin_plant.py in C (double), plus what a bench needs and the twin did
 * not have: load machine, braking resistor, holding brake, shaft torque, energies and slow ageing. SIMULATED.
 *
 * The X lists are the single definition of every structure: engine.py reads them from this file, so Python needs no
 * compiler to fill the bytes the browser receives. No pointer, no malloc, no printf, no libm.
 */
#ifndef TESTBENCH_PLANT_H
#define TESTBENCH_PLANT_H

#include "testbench_math.h"

#define TB_BUS_STIFF 0
#define TB_BUS_ONE_QUADRANT 1

#define TB_LOAD_CONSTANT 0  /* keeps its sign when the shaft turns back: a hanging weight */
#define TB_LOAD_OPPOSING 1  /* friction */
#define TB_LOAD_QUADRATIC 2 /* fan or pump: the given torque at load_base */
#define TB_LOAD_TABLE 3     /* torque against speed, scaled by the given torque */
#define TB_TABLE_POINTS 9   /* uniform from 0 to table_w_max */

#define TB_FAULT_NONE 0
#define TB_FAULT_OPEN_PHASE 1
#define TB_FAULT_RESISTANCE 2
#define TB_FAULT_DEMAGNETIZATION 3
#define TB_FAULT_RIPPLE 4
#define TB_FAULT_GAIN 5
#define TB_FAULT_OFFSET 6
#define TB_FAULT_ENCODER 7

#define TB_AGE_NONE 0
#define TB_AGE_RESISTANCE 1
#define TB_AGE_MAGNET 2
#define TB_AGE_OFFSET 3

/* ---- parameters, all double ---- */
#define TB_PLANT_PARAMS(X)                                                                                        \
    X(dt) X(r_s) X(l_d) X(l_q) X(psi) X(pole_pairs) X(j) X(j_load) X(b) X(v_source) X(theta0) X(omega0)           \
    X(noise_a) X(off_a) X(off_b) X(off_c) X(gain_a) X(gain_b) X(gain_c) X(enc_offset) X(enc_step) X(dead_time)    \
    X(i_step) X(i_full_scale) X(v_step) X(temp_step) X(est_kp) X(est_ki)                                          \
    X(ad00) X(ad01) X(ad10) X(ad11) X(bd0) X(bd1) X(ambient) X(temp_reference) X(alpha_copper) X(alpha_magnet)    \
    X(bus_c) X(res_on_v) X(res_off_v) X(res_ohm) X(res_c_th) X(res_r_th) X(nominal_torque)                        \
    X(load_base) X(load_smooth) X(table_w_max) X(brake_nm) X(age_final) X(age_seconds) X(ripple_phase)

/* ---- options, all int32 ---- */
#define TB_PLANT_OPTIONS(X) X(bus) X(resistor) X(noise) X(age_kind) X(age_phase) X(block_faulted)

typedef struct {
#define X(n) double n;
    TB_PLANT_PARAMS(X)
#undef X
    double table[TB_TABLE_POINTS]; /* share of the given torque */
#define X(n) int32_t n;
    TB_PLANT_OPTIONS(X)
#undef X
} tb_plant_cfg_t;

/* ---- state ---- */
#define TB_PLANT_STATE(X)                                                                                         \
    X(i_d) X(i_q) X(omega) X(theta) X(turns) X(v_dc) X(v_floor) X(t_w) X(t_h) X(t_res)                            \
    X(pend_a) X(pend_b) X(pend_c) X(theta_hat) X(omega_hat) X(r_s) X(psi)                                         \
    X(i_a) X(i_b) X(i_c) X(u_a) X(u_b) X(torque) X(torque_shaft) X(torque_meter) X(load) X(load_cmd)              \
    X(e_source) X(e_returned) X(e_resistor) X(e_copper) X(e_load) X(e_friction) X(e_motor) X(p_motor)             \
    X(meas_i_a) X(meas_i_b) X(meas_i_c) X(meas_theta) X(meas_omega) X(meas_v_dc) X(meas_temp)                     \
    X(fault_severity) X(fault_time) X(ripple_nm)

#define TB_PLANT_FLAGS(X) X(gates) X(resistor_on) X(resistor_enabled) X(load_type) X(fault) X(fault_phase) X(phase_open) X(braked)

typedef struct {
#define X(n) double n;
    TB_PLANT_STATE(X)
#undef X
#define X(n) int32_t n;
    TB_PLANT_FLAGS(X)
#undef X
    uint64_t rng; /* the bench's own generator: it is not NumPy's */
} tb_plant_t;

void tb_plant_init(const tb_plant_cfg_t *c, tb_plant_t *s, uint64_t seed);
/* One control period from t = k dt. The duties act one period later; gates = 0 acts at once. */
void tb_plant_step(const tb_plant_cfg_t *c, tb_plant_t *s, double t, const double *duty, int32_t gates);
void tb_plant_fault(tb_plant_t *s, double t, int32_t kind, double severity, int32_t phase);
void tb_plant_temperatures(const tb_plant_cfg_t *c, tb_plant_t *s, double loss_w);
double tb_uniform(uint64_t *rng);

#endif
