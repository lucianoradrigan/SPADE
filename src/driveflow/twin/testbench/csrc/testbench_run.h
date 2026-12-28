/*
 * testbench_run.h - the bench itself: sequence of the drive, operating mode, controller, boards and record.
 *
 * The controller is spade_ctrl_step() of twin/csrc, compiled from there. Everything that changes lives in tb_state_t,
 * without pointers to the outside, so a copy of its bytes is a saved point. The record (tb_log_t) is apart: replaying
 * an instant never writes on it. SIMULATED: nothing here talks to a board.
 */
#ifndef TESTBENCH_RUN_H
#define TESTBENCH_RUN_H

#include "spade_ctrl.h"
#include "spade_dnet.h"
#include "spade_link.h"
#include "testbench_plant.h"

#define TB_ABI 2

/* ---- phases of the drive ---- */
#define TB_PHASE_OFF 0
#define TB_PHASE_PRECHARGE 1
#define TB_PHASE_READY 2
#define TB_PHASE_RUNNING 3
#define TB_PHASE_STOPPING 4
#define TB_PHASE_TRIPPED 5
#define TB_PHASE_ESTOP 6
#define TB_PHASE_ALIGNING 7 /* looking for the angle: a study, not in the firmware */

/* ---- commands: id, three numbers ---- */
#define TB_CMD_POWER 1    /* a: 1 on, 0 off */
#define TB_CMD_RUN 2
#define TB_CMD_STOP 3
#define TB_CMD_ESTOP 4
#define TB_CMD_REARM 5
#define TB_CMD_SETPOINT 6 /* a: rad/s, or N m in torque control. Manual mode only */
#define TB_CMD_LOAD 7     /* a: N m, b: kind of load. Manual mode only */
#define TB_CMD_FAULT 8    /* a: kind, b: severity, c: phase */
#define TB_CMD_RESISTOR 9 /* a: 1 connected, 0 not */
#define TB_CMD_LINK 10    /* a: 1 connected, 0 cut (C2000 to ESP32-S3) */
#define TB_CMD_LINK_UP 11 /* a: 1 connected, 0 cut (ESP32-S3 to Raspberry Pi 5) */

/* ---- events: time, code, two numbers ---- */
#define TB_EVENTS(X)                                                                                              \
    X(1, power_on) X(2, ready) X(3, run) X(4, stop) X(5, stopped) X(6, segment) X(7, trip) X(8, emergency_stop)   \
    X(9, rearm) X(10, fault_injected) X(11, fault_removed) X(12, link_cut) X(13, link_restored) X(14, link_lost)  \
    X(15, resistor_on) X(16, setpoint) X(17, load) X(18, mode_complete) X(19, detector_alarm) X(20, refused)      \
    X(21, power_off) X(22, resistor_connected) X(23, resistor_removed) X(24, detector_reference) \
    X(25, alignment) X(26, angle_found) X(27, angle_not_found)

#define TB_MAX_SEGMENTS 64
#define TB_MAX_COMMANDS 4096
#define TB_MAX_EVENTS 2048
#define TB_RESERVED_EVENTS 512 /* never spent on segments, setpoints or the resistor */
#define TB_BINS 4000
#define TB_SAVES 400
#define TB_RING 2048

typedef struct {
    double duration_s, value, load_nm, ramp_s; /* value: rad/s, or N m in torque control */
    int32_t load_type, pad;
} tb_segment_t;

#define TB_RUN_PARAMS(X)                                                                                          \
    X(precharge_s) X(discharge_s) X(total_s) X(base_v_source) X(torque_limit)                                     \
    X(link_delay_s) X(link_jitter_s) X(link_loss) X(link_corrupt)                                                 \
    X(up_delay_s) X(up_jitter_s) X(up_loss) X(rpi_accel) X(rpi_jerk) X(rpi_speed_max) X(det_renew_c)                            \
    X(det_speed_min) X(det_speed_max) X(det_iq_min) X(det_settle_s)                                               \
    X(al_index) X(al_current) X(al_calibrate_s) X(al_ramp_s) X(al_hold_s) X(al_move_s) X(al_settle_s)             \
    X(al_window_s) X(al_damping) X(al_damping_share) X(al_follow) X(al_still) X(al_speed) X(al_accel) X(al_turns) \
    X(al_search_s) X(al_runaway_speed) X(al_runaway_turns) X(al_after_s)
#define TB_RUN_OPTIONS(X)                                                                                         \
    X(topology) X(torque_control) X(manual) X(segments) X(start_running) X(detector) X(load_type) \
    X(alignment) X(index_present) X(pad)

typedef struct {
    tb_plant_cfg_t plant;
#define X(n) double n;
    TB_RUN_PARAMS(X)
#undef X
#define X(n) int32_t n;
    TB_RUN_OPTIONS(X)
#undef X
    uint64_t seed;
    tb_segment_t segment[TB_MAX_SEGMENTS];
    spade_params_t ctrl, align_ctrl; /* the second one only for the start with alignment */
    spade_det_cfg_t det;
    spade_dnet_t net;
} tb_cfg_t;

/* ---- the boards above the C2000 ---- */
#define TB_QUEUE 6
#define TB_TREND 600

typedef struct {
    double at[TB_QUEUE];
    uint16_t octets[TB_QUEUE][SPADE_LINK_MAX_OCTETS];
    int32_t n[TB_QUEUE]; /* octets waiting; 0: free */
    int32_t sent, lost;
} tb_channel_t;

typedef struct {
    double at[TB_QUEUE], value[TB_QUEUE];
    int32_t used[TB_QUEUE];
    int32_t sent, lost;
} tb_numbers_t; /* the link of the Raspberry Pi 5 carries one number */

typedef struct {
    uint64_t rng;
    double esp_ref, esp_request, rpi_w, rpi_a, det_temp;
    tb_channel_t down, up;
    tb_numbers_t rpi_down, rpi_up;
    spade_link_rx_t rx_c2000, rx_esp;
    float window[2][SPADE_WINDOW_FLOATS];
    int32_t windows, sequence, esp_age, link_up, rpi_up_ok;
    int32_t runs_c2000, runs_reference, runs_detector, runs_rpi, late_ref; /* times each task ran; age of the last reference, periods */
    float score, thresholds;
    int32_t from_network, det_state, det_alarm, windows_scored, windows_over, over_in_a_row;
    spade_verdict_t verdict;
    spade_detector_t det;
    spade_resid_t resid;
    float link_ref;
    int32_t trend_n;
    float trend_temp[TB_TREND], trend_score[TB_TREND];
} tb_boards_t;

#define TB_ONE_BOARD 4 /* topology: one chip does the ramp, the control, the protections and the detector; no links */

#define TB_DET_NO_BOARD 0    /* T1: nobody watches */
#define TB_DET_CHANGING 1    /* not evaluated: operating point changing */
#define TB_DET_REFERENCE 2   /* learning the healthy reference of this point */
#define TB_DET_WATCHING 3
#define TB_DET_NOT_FITTED 4
#define TB_DET_OUTSIDE 5     /* not evaluated: outside the speeds and loads it was measured at (AI-N88) */

/* ---- the start with alignment (testbench_align.c) ---- */
#define TB_ALIGN_OFFSETS 1
#define TB_ALIGN_FIRST 2
#define TB_ALIGN_SECOND 3
#define TB_ALIGN_SEARCH 4
#define TB_ALIGN_FOUND 5
#define TB_ALIGN_DONE 6
#define TB_ALIGN_FAILED 7

#define TB_ALIGN_NOT_FOLLOWED 1
#define TB_ALIGN_NOT_STILL 2
#define TB_ALIGN_NO_INDEX 3
#define TB_ALIGN_TOO_LONG 4
#define TB_ALIGN_RUNAWAY 5

typedef struct {
    double turned, latched, last_theta, last_mech; /* the counter, and what the index needs */
    double offset[3], zero, used;                  /* zero: angle = turned + zero; used: the angle the controller receives */
    double turned_at_begin, first, from, sum, lo, hi;
    int32_t k, stage, reason, known, index_seen, found_k;
} tb_align_t;

typedef struct {
    tb_plant_t plant;
    tb_boards_t boards;
    tb_align_t align;
    double setpoint, target, reference, segment_from, load_target, load_from;
    double duty_a, duty_b, duty_c;
    int32_t k, phase, next_command, segment, segment_k, cycle, run_k, stopped_for;
    int32_t trips, first_trip, link_warned, steady_for, runs_ctrl, settled_for; /* an even count: the controller must start at a multiple of 8 octets */
    spade_meas_t meas;
    spade_out_t out;
    spade_ctrl_t ctrl; /* last: its first member is a pointer, whose size depends on the platform */
} tb_state_t;

/* ---- the record ---- */
#define TB_SIGNALS(X)                                                                                             \
    X(omega) X(reference) X(torque) X(load) X(torque_shaft) X(i_a) X(i_b) X(i_c) X(current) X(v_dc)               \
    X(t_winding) X(t_housing) X(t_resistor) X(i_d) X(i_q) X(p_source) X(score)

typedef enum {
#define X(n) TB_SIG_##n,
    TB_SIGNALS(X)
#undef X
    TB_NSIG
} tb_signal_t;

typedef struct { float lo, hi, sum; } tb_bin_t;
typedef struct { double t, a, b; int32_t code, pad; } tb_event_t;
typedef struct { double a, b, c; int32_t k, id; } tb_command_t;

typedef struct {
    tb_bin_t bin[TB_BINS][TB_NSIG];
    int32_t bin_periods, bins, in_bin, save_periods, saves, commands, events, events_dropped;
    int32_t save_k[TB_SAVES];
    tb_event_t event[TB_MAX_EVENTS];
    tb_command_t command[TB_MAX_COMMANDS];
    tb_state_t save[TB_SAVES];
} tb_log_t;

typedef struct {
    tb_cfg_t cfg;
    tb_state_t live, review; /* the bench, and the instant being looked at */
    float ring[2][TB_RING][TB_NSIG];
    tb_log_t log;
} tb_sim_t;

/* testbench_boards.c */
void tb_boards_init(const tb_cfg_t *c, tb_boards_t *b);
/* Before the controller: messages, schedulers. Returns the reference the C2000 receives and its link flags. */
float tb_boards_before(const tb_cfg_t *c, tb_boards_t *b, const tb_plant_t *p, int32_t k, double target, uint32_t *flags);
/* After the controller: residual window. */
void tb_boards_after(const tb_cfg_t *c, tb_boards_t *b, const tb_state_t *s, int32_t k, float reference);
/* testbench_align.c */
void tb_align_power(const tb_cfg_t *c, tb_align_t *a, const tb_plant_t *p);
void tb_align_encoder(const tb_cfg_t *c, tb_align_t *a, const tb_plant_t *p);
void tb_align_begin(tb_align_t *a);
void tb_align_step(const tb_cfg_t *c, tb_align_t *a, spade_ctrl_t *ctrl, spade_meas_t *m, const tb_plant_t *p, spade_out_t *o);
void tb_align_currents(const tb_align_t *a, spade_meas_t *m, const tb_plant_t *p);
void tb_detector_restart(tb_boards_t *b, int32_t state);

#endif
