"""Orchestrates one Scenario end-to-end -> a list of per-timestep records matching
export_parquet.py's schema. Two unrelated plant/controller pairs, dispatched by
scenario.plant_config_id (see scenario.py's docstring for the valid pairings):

- "dc_perm_ex_v1" / PICascadeController or MpcController (scenario.controller_type: "PI" or
  "MPC" -- see _DC_MOTOR_CONTROLLERS below and docs/patch10_implementacion_mpc.md): SCMLSystem +
  {PI,MPC} + BearingFaultLoad (electrical/MCSA fault path) + VibrationSynthesizer (mechanical
  fault path). Mirrors the loop sketched in docs/addendum_vibracion_v1.md Sec. 4, updated per Patch 3
  (docs/patch3_mejora_modulo_B.md): VibrationSynthesizer.step() no longer takes i_d/i_q/torque --
  Module B's excitation was found to have no exploitable dependence on those signals::

      for k in range(n_steps):
          action = controller.control(state, reference)
          state = scml_system.simulate(action)
          omega = extract_omega(state, scml_system)
          acc_x, acc_y, acc_z = vibration_synth.step(omega)
          record = {**state_to_dict(state), "acc_x": acc_x, ...}

- "vsc_dpc_v1" / DpcController: VscSystem + DpcController + RotatingReference (Macro-fase B.2,
  docs/macro_fase_B2_dpc_deployment.md). NOT the DC motor, no vibration/bearing physics -- a
  Voltage Source Converter has no motor, no mechanical side, nothing for Module B to attach to.
  This is why it is a genuinely separate code path here (`_run_vsc_scenario`), not a second
  controller branch inside the DC-motor loop above: the two loop bodies don't share a state
  representation, a controller interface, or which physical quantities are meaningful to record.
  Columns that don't apply to a VSC (rpm, torque_nm, acc_x/y/z, bpfo_hz, ...) are NaN in its
  records, same pattern as current_s/current_t already being NaN for the DC motor's single
  current channel.

- "pmsm_v1" / "FOC_MTPA" or "FOC_naive": the PMSM of control/classical/pmsm_foc.py
  (build_pmsm_system + DqCurrentController) tracking a constant dq current reference, MTPA or
  i_d = 0 for the same |i_s| (scenario.pmsm_current_ref_a). PMSM-only columns: i_d, i_q,
  i_d_ref, i_q_ref, u_d, u_q (physical volts, the controller's command), omega_rad_s; rpm and
  torque_nm are filled from the motor state; the DC-only and VSC-only columns are NaN. No fault
  model: label "normal".

- "buck_v1" / "PI": the averaged synchronous buck of sim/buck_system.py under
  control/classical/buck_pi.BuckVoltageController (expansion task E6), with an optional load step.
  Its own buck_* columns (export_parquet.BUCK_COLUMNS); every other plant's columns are NaN. Its
  period is the buck's own TAU (20 us), not this module's 100 us.
"""

import dataclasses
from pathlib import Path

import numpy as np
import yaml

from driveflow.control.classical import PICascadeController
from driveflow.control.dpc.controller import DEFAULT_SCHEDULE_REGION, DpcController, ScheduledDpcController
from driveflow.control.mpc import MpcController
from driveflow.control.dpc.reference import RotatingReference
from driveflow.datagen.fault_injection import BearingFaultLoad
from driveflow.datagen.scenario import Scenario
from driveflow.sim import (
    ContOneQuadrantConverter,
    DcMotorSystem,
    DcPermanentlyExcitedMotor,
    EulerSolver,
    IdealVoltageSupply,
    PolynomialStaticLoad,
    ScipySolveIvpSolver,
)
from driveflow.sim.vibration import (
    KAT_DATACENTER_6203_GEOMETRY,
    Mode,
    ModalAxis,
    ModalVibrationModel,
    VibrationSynthesizer,
)
from driveflow.sim.vibration import bearing_frequencies as bf
from driveflow.sim.vsc_system import VscSystem

TAU = 1e-4
#: Fine solver for Scenario.dc_plant_solver="rk45" (R2, S-16): the validation benches' RK45 setting
#: (experiments/run_stability_battery.py).
DC_RK45_TOL = 1e-9

#: DPC checkpoints of every DPC Scenario. Since 2026-10-20 (C1) a Scenario runs
#: control/dpc/controller.ScheduledDpcController: v3 (fine-tuned at 8.0064 ohm) inside
#: DEFAULT_SCHEDULE_REGION -- R 7.25-8.75 ohm with |v_ref| <= 62.5 V, or |v_ref| <= 10 V at
#: 5-12 ohm -- and v4 (fine-tuned over R = 3.5-1000 ohm, |v_ref| = 25-100 V) everywhere else.
#: Settled RMSE at 50 V: 1.18 V at 8 ohm (v4 alone: 2.52 V), 3.1 V at 4 ohm, 2.9 V at 20 ohm,
#: 1.9 V at 1 kohm; 1.75 V at 8 ohm / 10 V (v4 alone: 4.24 V). Not configurable per-Scenario.
#: _DPC_WEIGHTS_PATH (v4, the wide-range network) is also what the VSC page's row-by-row
#: upload evaluator uses.
_DPC_NOMINAL_WEIGHTS_PATH = Path(__file__).resolve().parents[3] / "configs" / "dpc_trained_v3_closed_loop.weights.h5"
_DPC_WEIGHTS_PATH = Path(__file__).resolve().parents[3] / "configs" / "dpc_trained_v4_r_range.weights.h5"
#: Matches the constant R found in Data4train.mat's holdout split -- see
#: docs/macro_fase_B1_dpc.md. Not a Scenario field yet: no data exists to validate any other R.
_VSC_R_OHM = 8.0064

_CALIBRATION_PATH = Path(__file__).resolve().parents[3] / "configs" / "vibration_module_b.yaml"
#: Used only if configs/vibration_module_b.yaml has not been generated yet (see
#: experiments/calibrate_module_b.py) -- coarse, uncalibrated placeholder so the pipeline is still
#: runnable end-to-end without the Paderborn dataset.
_FALLBACK_MODES = [Mode(natural_freq_hz=800.0, damping_ratio=0.03), Mode(natural_freq_hz=2400.0, damping_ratio=0.03)]
_FALLBACK_BACKGROUND_GAIN = 0.05

#: KAt-DataCenter records a SINGLE accelerometer axis per run (vibration_1, see calibration.py's
#: module docstring), so only one axis of Module B was actually calibrated against real PSDs.
#: These per-axis scale factors are NOT measured -- they are a documented assumption about
#: typical radial/axial stiffness asymmetry in a ball-bearing housing (x = the calibrated/
#: measured radial direction; y = the orthogonal radial direction, similar order of stiffness but
#: not identical; z = axial, much lower vibration energy for a radial ball bearing under
#: primarily radial load). Without them all three axes would be literal copies of each other,
#: which is not how a real 3-axis accelerometer reads even along uncalibrated axes.
_AXIS_PROFILE = {
    "x": {"gain_scale": 1.00, "freq_scale": 1.00, "damping_scale": 1.00},
    "y": {"gain_scale": 0.80, "freq_scale": 1.05, "damping_scale": 1.15},
    "z": {"gain_scale": 0.35, "freq_scale": 0.92, "damping_scale": 0.85},
}


def _load_module_b_calibration():
    if _CALIBRATION_PATH.exists():
        with open(_CALIBRATION_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        modes = [Mode(**m) for m in data["modes"]]
        background_gain = data.get("background_noise_gain", _FALLBACK_BACKGROUND_GAIN)
        return modes, background_gain
    return _FALLBACK_MODES, _FALLBACK_BACKGROUND_GAIN


#: Load of the stock DC motor (dc_perm_ex_v1): PolynomialStaticLoad a (N*m), b (N*m*s/rad), c, j_load.
STOCK_DC_LOAD_PARAMETER = dict(a=0.01, b=0.05, c=0.0, j_load=0.0025)
#: Friction of any other DC motor at its rated speed, as a fraction of its rated torque, half
#: constant (a) and half viscous (b*omega) -- user decision 2026-11-02 (round Assistant 0b, D1). The
#: stock load is 94 % of the stock rated torque at rated speed; scaling that would leave other motors
#: unable to carry rated load.
SCALED_FRICTION_FRACTION = 0.02


def scaled_dc_load_parameter(rated_torque_nm: float, rated_omega_rad_s: float) -> dict:
    """Default load of a non-stock DC motor: a + b*omega_rated = 2 % of the rated torque."""
    half = 0.5 * SCALED_FRICTION_FRACTION * float(rated_torque_nm)
    return dict(a=half, b=half / float(rated_omega_rad_s), c=0.0, j_load=STOCK_DC_LOAD_PARAMETER["j_load"])


def dc_default_load_parameter(motor_parameter_overrides: dict | None, nominal_overrides: dict | None) -> dict | None:
    """The default load of dc_perm_ex_v1 for this motor, or None for the stock load (callers then
    keep their original code path). Scaled only when the motor parameters are changed AND its rated
    torque and speed are known (dc_nominal_overrides 'torque' and 'omega'); otherwise the stock load
    stays, as before 2026-11-02."""
    nominal = nominal_overrides or {}
    if not motor_parameter_overrides or "torque" not in nominal or "omega" not in nominal:
        return None
    return scaled_dc_load_parameter(nominal["torque"], nominal["omega"])


#: dc_pmg132_v1 (round Assistant 0b, D3): the Perm-Motor PMG 132 datasheet at 60 V
#: (docs/audit/assistant/f0_7_s20_pmg132.md). psi_e from P/(omega*I) = 5970 W / (300.5 rad/s * 110 A).
#: The datasheet gives no speed limit: GEM's 400 rad/s is kept.
PMG132_MOTOR_PARAMETER = dict(r_a=16e-3, l_a=19e-6, psi_e=0.181, j_rotor=0.025)
PMG132_NOMINAL_VALUES = dict(omega=2870 * 2 * np.pi / 60, torque=20.0, i=110.0, u=60.0)
PMG132_LIMITS = dict(omega=400.0, torque=38.0, i=200.0, u=60.0)


def _build_pmg132_plant(scenario: Scenario):
    """Motor, load parameter and supply of dc_pmg132_v1, with the Scenario's overrides merged in."""
    nominal = {**PMG132_NOMINAL_VALUES, **(scenario.dc_nominal_overrides or {})}
    motor = DcPermanentlyExcitedMotor(motor_parameter={**PMG132_MOTOR_PARAMETER, **(scenario.motor_parameter_overrides or {})},
                                      nominal_values=nominal, limit_values={**PMG132_LIMITS, **(scenario.dc_limit_overrides or {})})
    load = scaled_dc_load_parameter(nominal["torque"], nominal["omega"])
    load["a"] += scenario.load_torque_nm or 0.0
    return motor, load, IdealVoltageSupply(u_nominal=65.0 if scenario.dc_supply_v is None else scenario.dc_supply_v)


def build_plant(scenario: Scenario) -> DcMotorSystem:
    """Builds the SCMLSystem for scenario.plant_config_id: the DC permanently-excited motor of GEM
    (dc_perm_ex_v1) or of the PMG 132 datasheet (dc_pmg132_v1). The other plants have their own
    runners below.
    """
    if scenario.plant_config_id in Scenario.DC_V2_BASE:
        # v2 (decision E3): the v1 plant with the discontinuous-conduction converter "dcm_exact" unless another
        # v2 converter model is given; the records keep the v2 id (the caller's scenario is not changed).
        return build_plant(dataclasses.replace(scenario, plant_config_id=Scenario.DC_V2_BASE[scenario.plant_config_id],
                                               dc_converter_model=scenario.dc_converter_model or "dcm_exact"))
    if scenario.plant_config_id not in ("dc_perm_ex_v1", "dc_pmg132_v1"):
        raise NotImplementedError(f"Unknown plant_config_id {scenario.plant_config_id!r}")
    if scenario.plant_config_id == "dc_pmg132_v1":
        motor, load_parameter, supply = _build_pmg132_plant(scenario)
        extra_electrical = [(ft, scenario.electrical_severity, oo) for ft, oo in (scenario.extra_faults or [])]
        load = BearingFaultLoad(PolynomialStaticLoad(load_parameter=load_parameter), fault_type=scenario.fault_type, geometry=KAT_DATACENTER_6203_GEOMETRY,
                                severity=scenario.electrical_severity, order_override=scenario.fault_order_override, extra_faults=extra_electrical)
        return _dc_system(scenario, motor, load, supply)

    scaled = dc_default_load_parameter(scenario.motor_parameter_overrides, scenario.dc_nominal_overrides)
    if scaled is None and scenario.load_torque_nm is None:
        base_load = PolynomialStaticLoad(load_parameter=dict(a=0.01, b=0.05, c=0.0, j_load=0.0025))
    elif scaled is None:  # F0.1: the passive load torque joins the constant (Coulomb) term a
        base_load = PolynomialStaticLoad(load_parameter=dict(a=0.01 + scenario.load_torque_nm, b=0.05, c=0.0, j_load=0.0025))
    else:  # 0b D1: another motor with known ratings gets a friction scaled to it
        base_load = PolynomialStaticLoad(load_parameter={**scaled, "a": scaled["a"] + (scenario.load_torque_nm or 0.0)})
    extra_electrical = [(ft, scenario.electrical_severity, oo) for ft, oo in (scenario.extra_faults or [])]
    load = BearingFaultLoad(
        base_load,
        fault_type=scenario.fault_type,
        geometry=KAT_DATACENTER_6203_GEOMETRY,
        severity=scenario.electrical_severity,
        order_override=scenario.fault_order_override,
        extra_faults=extra_electrical,
    )
    if scenario.dc_supply_v is None and scenario.dc_limit_overrides is None and scenario.dc_nominal_overrides is None:
        motor = DcPermanentlyExcitedMotor(motor_parameter=scenario.motor_parameter_overrides)
        supply = IdealVoltageSupply(u_nominal=65.0)  # motor is rated u=60V, see DcPermanentlyExcitedMotor
    else:  # F0.2: another supply voltage and/or motor limits and nominal values
        motor = DcPermanentlyExcitedMotor(motor_parameter=scenario.motor_parameter_overrides, nominal_values=scenario.dc_nominal_overrides,
                                          limit_values=scenario.dc_limit_overrides)
        supply = IdealVoltageSupply(u_nominal=65.0 if scenario.dc_supply_v is None else scenario.dc_supply_v)
    return _dc_system(scenario, motor, load, supply)


#: Substeps per period of the discontinuous-conduction converter model when dc_plant_substeps is not
#: given (S21-2; its convergence is in docs/audit/assistant/s21_2_dcm_convergence.md).
DCM_DEFAULT_SUBSTEPS = 100


def _dc_system(scenario: Scenario, motor, load, supply):
    """The DC plant. dc_converter_model None or "gem": DcMotorSystem exactly as before (byte-identical).
    "dcm": the same components with the one-quadrant converter re-evaluated inside the period and
    discontinuous conduction (sim/dc_dcm.py, S-21)."""
    if scenario.dc_converter_model == "dcm_exact":
        from driveflow.sim.dc_dcm import DcmExactDcMotorSystem

        return DcmExactDcMotorSystem(converter=ContOneQuadrantConverter(), motor=motor, load=load, supply=supply, ode_solver=EulerSolver(), tau=TAU)
    if scenario.dc_converter_model == "dcm":
        from driveflow.sim.dc_dcm import DcmDcMotorSystem

        return DcmDcMotorSystem(converter=ContOneQuadrantConverter(), motor=motor, load=load, supply=supply, ode_solver=EulerSolver(), tau=TAU,
                                substeps=scenario.dc_plant_substeps or DCM_DEFAULT_SUBSTEPS)
    return DcMotorSystem(
        converter=ContOneQuadrantConverter(),
        motor=motor,
        load=load,
        supply=supply,
        ode_solver=dc_ode_solver(scenario),
        tau=TAU,
    )


def dc_ode_solver(scenario: Scenario):
    """The DC plant's ODE solver: one Euler step per TAU unless the Scenario asks for a reference
    integration (dc_plant_solver / dc_plant_substeps, R2). The default object is EulerSolver(), the
    production plant unchanged."""
    if scenario.dc_plant_solver == "rk45":
        return ScipySolveIvpSolver(method="RK45", rtol=DC_RK45_TOL, atol=DC_RK45_TOL)
    return EulerSolver() if scenario.dc_plant_substeps is None else EulerSolver(nsteps=scenario.dc_plant_substeps)


def build_vibration_synthesizer(scenario: Scenario) -> VibrationSynthesizer:
    modes, background_gain = _load_module_b_calibration()
    axes = {
        axis: ModalAxis(
            [
                Mode(
                    natural_freq_hz=m.natural_freq_hz * profile["freq_scale"],
                    damping_ratio=min(0.95, m.damping_ratio * profile["damping_scale"]),
                    gain=m.gain * profile["gain_scale"],
                )
                for m in modes
            ]
        )
        for axis, profile in _AXIS_PROFILE.items()
    }
    module_b = ModalVibrationModel(
        axes,
        KAT_DATACENTER_6203_GEOMETRY,
        n_substeps=10,
        background_gain=background_gain,
        seed=scenario.seed,
    )
    synth = VibrationSynthesizer(module_b, tau=TAU)
    extra_mechanical = [(ft, scenario.mechanical_severity, oo) for ft, oo in (scenario.extra_faults or [])]
    synth.set_fault(scenario.fault_type, scenario.mechanical_severity, order_override=scenario.fault_order_override, extra_faults=extra_mechanical)
    return synth


_DC_MOTOR_CONTROLLERS = {"PI": PICascadeController, "MPC": MpcController}


def _run_dc_motor_scenario(scenario: Scenario) -> list:
    system = build_plant(scenario)
    controller_kwargs = {"setpoint_weight": scenario.pi_setpoint_weight} if scenario.controller_type == "PI" and scenario.pi_setpoint_weight is not None else {}
    controller = _DC_MOTOR_CONTROLLERS[scenario.controller_type](system, **controller_kwargs)
    vibration_synth = build_vibration_synthesizer(scenario)

    system.seed(np.random.SeedSequence(scenario.seed))
    state = system.reset()
    controller.reset()
    # explicit seed: BackgroundNoiseGenerator.reset(seed=None) would otherwise draw a fresh,
    # non-reproducible sequence, undoing the seeding ModalVibrationModel already got at
    # construction (see build_vibration_synthesizer)
    vibration_synth.reset(seed=scenario.seed)

    n_steps = int(round(scenario.duration_s / TAU))
    # True whenever ANY fault is active -- the primary (fault_type) or any of extra_faults (e.g.
    # dashboard's "healthy" primary with additional fault types combined in on top of it).
    any_fault_active = scenario.fault_type is not None or bool(scenario.extra_faults)
    records = []
    for k in range(n_steps):
        if scenario.torque_ref_nm is not None:
            action = controller.control_torque(state, scenario.torque_ref_nm)
        else:
            action = controller.control(state, scenario.omega_ref_rad_s)
        state = system.simulate(action)
        physical = state * system.limits

        omega = float(physical[system.OMEGA_IDX])
        torque = float(physical[system.TORQUE_IDX])
        current = float(physical[system.CURRENTS_IDX[0]])
        voltage = float(physical[system.VOLTAGES_IDX[0]])

        acc_x, acc_y, acc_z = vibration_synth.step(omega)

        if any_fault_active:
            fault_freqs = bf.fault_frequencies_hz(omega / (2 * np.pi), KAT_DATACENTER_6203_GEOMETRY)
        else:
            fault_freqs = {"outer_race": np.nan, "inner_race": np.nan, "ball": np.nan, "cage": np.nan}

        records.append(
            {
                "timestamp_s": (k + 1) * TAU,
                "current_r": current,
                "current_s": np.nan,  # DcMotorSystem has a single current channel -- see runner.py's docstring
                "current_t": np.nan,
                "acc_x": float(acc_x),
                "acc_y": float(acc_y),
                "acc_z": float(acc_z),
                "vibration_source": vibration_synth.vibration_source,
                "audio": np.nan,  # out of scope, per the addendum's schema (Sec. 6)
                "rpm": omega * 60.0 / (2 * np.pi),
                "torque_nm": torque,
                "voltage_v": voltage,
                "label": scenario.label,
                "electrical_severity_nm": scenario.electrical_severity if any_fault_active else 0.0,
                "mechanical_severity": scenario.mechanical_severity if any_fault_active else 0.0,
                "dataset_id": scenario.scenario_id,
                "source_file": scenario.scenario_id,
                "fs_hz": 1.0 / TAU,
                "controller_type": scenario.controller_type,
                "plant_config_id": scenario.plant_config_id,
                "bpfo_hz": fault_freqs["outer_race"],
                "bpfi_hz": fault_freqs["inner_race"],
                "bsf_hz": fault_freqs["ball"],
                "ftf_hz": fault_freqs["cage"],
                "seed": scenario.seed,
                # VSC-only columns (see _run_vsc_scenario) -- not applicable to a DC motor.
                "v_ref_real": np.nan,
                "v_ref_imag": np.nan,
                "vc_real": np.nan,
                "vc_imag": np.nan,
                "i_f_real": np.nan,
                "i_f_imag": np.nan,
            }
        )

    _apply_white_noise(records, scenario)
    return records


def _apply_white_noise(records: list, scenario: Scenario) -> None:
    """Adds white Gaussian noise to current_r (electrical_noise_pct) and/or acc_x/acc_y/acc_z
    (mechanical_noise_pct) in place, sized as a percentage of each signal's own std dev over the
    run -- a percentage of a fixed physical constant would either swamp a near-zero-amplitude
    healthy signal or be invisible on a saturated one, so each column's own spread is the only
    scale-free reference available. A no-op at the (default) 0% -- existing callers/tests that
    never set these fields see byte-identical output. Uses a dedicated RNG (not
    scenario.seed's SCMLSystem/ModalVibrationModel seeding above) so turning noise on/off doesn't
    change the underlying simulated trajectory, only what's added on top of it.
    """
    if scenario.electrical_noise_pct <= 0 and scenario.mechanical_noise_pct <= 0:
        return
    rng = np.random.default_rng(scenario.seed)
    if scenario.electrical_noise_pct > 0:
        values = np.array([r["current_r"] for r in records])
        std = values.std()
        noise = rng.normal(0.0, scenario.electrical_noise_pct / 100.0 * std, size=len(values))
        for r, n in zip(records, noise):
            r["current_r"] = float(r["current_r"] + n)
    if scenario.mechanical_noise_pct > 0:
        for axis in ("acc_x", "acc_y", "acc_z"):
            values = np.array([r[axis] for r in records])
            std = values.std()
            noise = rng.normal(0.0, scenario.mechanical_noise_pct / 100.0 * std, size=len(values))
            for r, n in zip(records, noise):
                r[axis] = float(r[axis] + n)


def _run_vsc_scenario(scenario: Scenario) -> list:
    r_ohm = scenario.load_resistance_ohm if scenario.load_resistance_ohm is not None else _VSC_R_OHM
    if scenario.vsc_capacitor_scale is not None or scenario.vsc_esr_ohm is not None:
        from driveflow.sim.vsc_faults import DegradedVscSystem

        system = DegradedVscSystem(r_ohm, c_scale=scenario.vsc_capacitor_scale or 1.0, esr_ohm=scenario.vsc_esr_ohm or 0.0, tau=TAU)
    else:
        system = VscSystem(load_resistance_ohm=r_ohm, tau=TAU)
    controller = ScheduledDpcController(_DPC_NOMINAL_WEIGHTS_PATH, _DPC_WEIGHTS_PATH, r_ohm, DEFAULT_SCHEDULE_REGION)
    # No randomness in this plant/controller to seed (see scenario.py's docstring) -- seed instead
    # picks the reference's starting phase, so different seeds still give distinguishable runs.
    phase0 = (scenario.seed % 360) * (2 * np.pi / 360)
    # Only pass magnitude_v/omega_rad_s when explicitly set -- letting RotatingReference's own
    # dataclass defaults (50.0V, grid frequency) apply otherwise, rather than duplicating those
    # constants here.
    reference_kwargs = dict(tau=TAU, phase0_rad=phase0)
    if scenario.reference_magnitude_v is not None:
        reference_kwargs["magnitude_v"] = scenario.reference_magnitude_v
    if scenario.reference_omega_rad_s is not None:
        reference_kwargs["omega_rad_s"] = scenario.reference_omega_rad_s
    reference = RotatingReference(**reference_kwargs)

    state = system.reset()
    controller.reset()

    n_steps = int(round(scenario.duration_s / TAU))
    records = []
    limit = scenario.vsc_voltage_limit_v
    for k in range(n_steps):
        v_o_real, v_o_imag = controller.control(state, reference, k)
        saturated = False
        if limit is not None:
            clipped_real, clipped_imag = float(np.clip(v_o_real, -limit, limit)), float(np.clip(v_o_imag, -limit, limit))
            saturated = clipped_real != v_o_real or clipped_imag != v_o_imag
            v_o_real, v_o_imag = clipped_real, clipped_imag
        state = system.simulate(v_o_real, v_o_imag)
        vref_real, vref_imag = reference.at_step(k)

        records.append(
            {
                "timestamp_s": (k + 1) * TAU,
                "current_r": np.nan,  # DC-motor-only columns (see _run_dc_motor_scenario) -- a
                "current_s": np.nan,  # VSC has no abc/dq motor current, this plant's currents are
                "current_t": np.nan,  # i_f_real/i_f_imag below.
                "acc_x": np.nan,
                "acc_y": np.nan,
                "acc_z": np.nan,
                "vibration_source": None,
                "audio": np.nan,
                "rpm": np.nan,
                "torque_nm": np.nan,
                "voltage_v": np.nan,
                "label": "capacitor_degraded" if (scenario.vsc_capacitor_scale not in (None, 1.0) or scenario.vsc_esr_ohm) else "normal",
                "electrical_severity_nm": 0.0,
                "mechanical_severity": 0.0,
                "dataset_id": scenario.scenario_id,
                "source_file": scenario.scenario_id,
                "fs_hz": 1.0 / TAU,
                "controller_type": scenario.controller_type,
                "plant_config_id": scenario.plant_config_id,
                "bpfo_hz": np.nan,
                "bpfi_hz": np.nan,
                "bsf_hz": np.nan,
                "ftf_hz": np.nan,
                "seed": scenario.seed,
                "v_ref_real": vref_real,
                "v_ref_imag": vref_imag,
                "vc_real": state.vc_real,
                "vc_imag": state.vc_imag,
                "i_f_real": state.i_f_real,
                "i_f_imag": state.i_f_imag,
                "v_o_real": float(v_o_real),
                "v_o_imag": float(v_o_imag),
                "v_o_saturated": saturated,
            }
        )
    return records


def _run_pmsm_scenario(scenario: Scenario) -> list:
    from driveflow.control.classical.pmsm_foc import MOTOR_PARAMS, TAU as PMSM_TAU, DqCurrentController, build_pmsm_system, mtpa_id_iq, torque_of

    i_s = float(scenario.pmsm_current_ref_a)
    if scenario.pmsm_motor_parameters is None:
        mp = MOTOR_PARAMS
        if scenario.controller_type == "FOC_MTPA":
            i_d_ref, i_q_abs = mtpa_id_iq(abs(i_s))
            i_q_ref = float(np.sign(i_s) * i_q_abs)
        else:  # FOC_naive
            i_d_ref, i_q_ref = 0.0, i_s
        system = build_pmsm_system()
        controller = DqCurrentController(system)
    else:  # F0.3: one merged parameter dict for the plant, the controller, MTPA and the torque
        extra = dict(scenario.pmsm_motor_parameters)
        u_supply = extra.pop("u_supply", None)
        mp = {**MOTOR_PARAMS, **extra}
        if scenario.controller_type == "FOC_MTPA":
            i_d_ref, i_q_abs = mtpa_id_iq(abs(i_s), mp=mp)
            i_q_ref = float(np.sign(i_s) * i_q_abs)
        else:  # FOC_naive
            i_d_ref, i_q_ref = 0.0, i_s
        system = build_pmsm_system(mp=mp) if u_supply is None else build_pmsm_system(mp=mp, u_supply=u_supply)
        controller = DqCurrentController(system, mp=mp)
    system.seed(np.random.SeedSequence(scenario.seed))
    state = system.reset()
    controller.reset()
    half = system.supply.u_nominal / 2.0
    n_steps = int(round(scenario.duration_s / PMSM_TAU))
    records = []
    for k in range(n_steps):
        action, _ = controller.control(state, system, i_d_ref, i_q_ref)
        state = system.simulate(action)
        physical = state * system.limits
        i_d, i_q = float(physical[system.CURRENTS_IDX[3]]), float(physical[system.CURRENTS_IDX[4]])
        omega = float(physical[system.OMEGA_IDX])
        records.append(
            {
                "timestamp_s": (k + 1) * PMSM_TAU,
                "current_r": np.nan, "current_s": np.nan, "current_t": np.nan,
                "acc_x": np.nan, "acc_y": np.nan, "acc_z": np.nan, "vibration_source": None, "audio": np.nan,
                "rpm": omega * 60.0 / (2 * np.pi),
                "torque_nm": torque_of(i_d, i_q, mp),
                "voltage_v": np.nan,
                "label": "normal",
                "electrical_severity_nm": 0.0, "mechanical_severity": 0.0,
                "dataset_id": scenario.scenario_id, "source_file": scenario.scenario_id, "fs_hz": 1.0 / PMSM_TAU,
                "controller_type": scenario.controller_type, "plant_config_id": scenario.plant_config_id,
                "bpfo_hz": np.nan, "bpfi_hz": np.nan, "bsf_hz": np.nan, "ftf_hz": np.nan,
                "seed": scenario.seed,
                "v_ref_real": np.nan, "v_ref_imag": np.nan, "vc_real": np.nan, "vc_imag": np.nan, "i_f_real": np.nan, "i_f_imag": np.nan,
                "i_d": i_d, "i_q": i_q, "i_d_ref": float(i_d_ref), "i_q_ref": float(i_q_ref),
                "u_d": float(action[0] * half), "u_q": float(action[1] * half),
                "omega_rad_s": omega,
            }
        )
    return records


BUCK_DEFAULT_VOUT_REF_V = 24.0


def build_buck(scenario: Scenario):
    """(BuckSystem, v_ref, load_step) for a buck_v1 Scenario; load_step is (k, R) or None.
    Shared with envs/native.BuckEnv so both build the identical plant."""
    from driveflow.sim.buck_system import TAU as BUCK_TAU, BuckParams, BuckSystem

    fields = dict(scenario.buck_parameter_overrides or {})
    if scenario.buck_vin_v is not None:
        fields["v_in_v"] = scenario.buck_vin_v
    if scenario.load_resistance_ohm is not None:
        fields["load_resistance_ohm"] = scenario.load_resistance_ohm
    system = BuckSystem(BuckParams(**fields), tau=BUCK_TAU)
    v_ref = scenario.buck_vout_ref_v if scenario.buck_vout_ref_v is not None else BUCK_DEFAULT_VOUT_REF_V
    step = None
    if scenario.buck_load_step_ohm is not None:
        t_step = scenario.buck_load_step_time_s if scenario.buck_load_step_time_s is not None else scenario.duration_s / 2
        step = (int(round(t_step / BUCK_TAU)), float(scenario.buck_load_step_ohm))
    return system, float(v_ref), step


def _run_buck_scenario(scenario: Scenario) -> list:
    """Averaged synchronous buck (sim/buck_system.py) under BuckVoltageController (expansion task
    E6). Buck-only columns: buck_v_out, buck_i_l, buck_v_ref, buck_i_ref, buck_duty (applied),
    buck_v_in, buck_load_ohm (R during that step); every other plant's columns are NaN."""
    from driveflow.control.classical.buck_pi import BuckVoltageController

    system, v_ref, step = build_buck(scenario)
    controller = BuckVoltageController(system)
    state = system.reset()
    controller.reset()
    n_steps = int(round(scenario.duration_s / system.tau))
    records = []
    for k in range(n_steps):
        if step is not None and k == step[0]:
            system.set_load(step[1])
        duty = controller.control(state, v_ref)
        state = system.simulate(duty)
        records.append(
            {
                "timestamp_s": (k + 1) * system.tau,
                "current_r": np.nan, "current_s": np.nan, "current_t": np.nan,
                "acc_x": np.nan, "acc_y": np.nan, "acc_z": np.nan, "vibration_source": None, "audio": np.nan,
                "rpm": np.nan, "torque_nm": np.nan, "voltage_v": np.nan,
                "label": "normal",
                "electrical_severity_nm": 0.0, "mechanical_severity": 0.0,
                "dataset_id": scenario.scenario_id, "source_file": scenario.scenario_id, "fs_hz": 1.0 / system.tau,
                "controller_type": scenario.controller_type, "plant_config_id": scenario.plant_config_id,
                "bpfo_hz": np.nan, "bpfi_hz": np.nan, "bsf_hz": np.nan, "ftf_hz": np.nan,
                "seed": scenario.seed,
                "v_ref_real": np.nan, "v_ref_imag": np.nan, "vc_real": np.nan, "vc_imag": np.nan, "i_f_real": np.nan, "i_f_imag": np.nan,
                "buck_v_out": state.v_out, "buck_i_l": state.i_l, "buck_v_ref": v_ref, "buck_i_ref": controller.last_i_ref,
                "buck_duty": min(1.0, max(0.0, float(duty))), "buck_v_in": system.params.v_in_v, "buck_load_ohm": system.load_resistance_ohm,
            }
        )
    return records


_SCENARIO_RUNNERS = {
    "dc_perm_ex_v1": _run_dc_motor_scenario,
    "dc_pmg132_v1": _run_dc_motor_scenario,
    "dc_perm_ex_v2": _run_dc_motor_scenario,
    "dc_pmg132_v2": _run_dc_motor_scenario,
    "vsc_dpc_v1": _run_vsc_scenario,
    "pmsm_v1": _run_pmsm_scenario,
    "buck_v1": _run_buck_scenario,
}


def _run_plecs_scenario(scenario: Scenario) -> list:
    """One PLECS RPC simulation of a ``plecs_rpc_batch`` profile (task E2, dataset route only:
    the control lives in the circuit). Records carry timestamp_s, the manifest's outputs and the
    ModelVars of THIS run on every row; they do not follow the motor schema of export_parquet
    (records_to_dataframe), which describes SPADE's native plants."""
    from driveflow.integrations.plecs import batch
    from driveflow.integrations.plecs.rpc_client import PlecsRpcClient
    from driveflow.runs.profiles import is_stale
    from driveflow.runs.store import RunStore

    profile = RunStore().get_profile(scenario.plant_config_id[len(Scenario.PLECS_PREFIX):])
    if profile.kind != batch.KIND:
        raise ValueError(f"profile {profile.profile_id} is a {profile.kind} profile, not {batch.KIND}")
    if is_stale(profile, profile.parameters["circuit_path"]):
        raise ValueError(f"profile {profile.profile_id} is stale: the circuit changed since it was created. Re-run verification.")
    man = batch.profile_manifest(profile)
    values = {v.name: v.default for v in man.model_vars}
    values.update(scenario.plecs_model_vars or {})
    client = PlecsRpcClient(profile.parameters["rpc_url"])
    model = client.load(profile.parameters["circuit_path"])
    try:
        df, _ = batch.run_condition(client, model, man, values, scenario.duration_s, scenario.plecs_time_limit_s or 60.0, scenario.plecs_output_points)
    finally:
        client.close(model)
    df["plant_config_id"], df["controller_type"], df["dataset_id"], df["source_file"], df["seed"] = (
        scenario.plant_config_id, scenario.controller_type, scenario.scenario_id, scenario.scenario_id, scenario.seed)
    return df.to_dict(orient="records")


def run_scenario(scenario: Scenario) -> list:
    """Runs one Scenario to completion and returns its per-timestep records (list of dict).
    Dispatches on plant_config_id -- see this module's docstring for why the DC-motor and VSC
    paths are separate functions rather than branches inside one loop. "plecs:<profile_id>"
    goes to the PLECS RPC path (task E2).
    """
    if scenario.is_plecs:
        return _run_plecs_scenario(scenario)
    return _SCENARIO_RUNNERS[scenario.plant_config_id](scenario)


def run_scenarios(scenarios) -> list:
    """Runs several scenarios, returns a list of their record-lists (one per scenario)."""
    return [run_scenario(s) for s in scenarios]


def run_flow(scenarios: list) -> list:
    """Runs an ordered sequence of Scenarios back-to-back and concatenates them into ONE
    continuous timeline -- viz/dashboard.py's "Advanced Flow" mode, for exploring combinations of
    different operating states (control mode, setpoint, fault) run in a chosen order.

    Each segment is its OWN independent simulation: build_plant()/reset() runs fresh for every
    scenario in the list, not a continuation of the previous segment's exact instantaneous
    electromechanical state. "Flow" here means a sequence of different operating states shown
    together on one timeline, not one continuous ODE trajectory threaded across fault/reference
    changes -- true state-continuous segment transitions would need BearingFaultLoad to support a
    fixed, pre-allocated number of fault "slots" so its ODE state-vector size never changes
    mid-run (today it's sized from however many faults are active at construction, see
    datagen/fault_injection.py), which is a real change to that class, not made here.

    Args:
        scenarios: Ordered list of Scenario instances, one per segment. Each keeps its own
            duration_s/control mode/setpoint/fault/severity/noise; typically share the same
            motor_parameter_overrides and seed (the caller's choice, not enforced here) so at
            least the PLANT DEFINITION -- not its instantaneous state -- is consistent across
            segments.

    Returns:
        list(dict): All segments' records concatenated in order, each with timestamp_s offset by
        the cumulative duration of prior segments (so the whole flow reads as one timeline), plus
        two extra keys not part of export_parquet.py's schema (this is a dashboard-only view, not
        a dataset-generation path): "segment_index" (0-based position in `scenarios`) and
        "segment_label" (that segment's own Scenario.label).
    """
    all_records = []
    t_offset = 0.0
    for i, scenario in enumerate(scenarios):
        records = run_scenario(scenario)
        for r in records:
            r["timestamp_s"] = r["timestamp_s"] + t_offset
            r["segment_index"] = i
            r["segment_label"] = scenario.label
        all_records.extend(records)
        t_offset += scenario.duration_s
    return all_records
