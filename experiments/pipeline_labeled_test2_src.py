"""Pipeline, second round (Luciano 2026-12-15): a NEW test part of B1, written after the first test part became development.

Every text below was written for this set by Claude Code on 2026-12-15, before the new B8 and before any run on it.
**Declared:** the author knows every earlier bank (F1.11–F1.13, robustness v1–v8, the platform set, PLAN_V040 A1/A3, the
blind sets, B1 dev and B1's first test part, which is now development) and the failures of the first B8, including the
nine F1.13 requests analysed case by case. Each text is checked against every reserved text, B1's first test part included,
with the near-duplicate filter (``experiments/holdout.py``, 5-gram Jaccard >= 0.55) and against the other texts of this set;
a text that is too close is rewritten here, never dropped silently.

Labels as in ``pipeline_labeled_src.py``. Values are in the field's unit; a relative value of the stock DC motor
``dc_perm_ex_v2`` is resolved with its rating (300 rad/s, 16 N*m; limits 400 rad/s, 38 N*m); ``value: null`` means SPADE
must ask. A list of values is ``values_list`` (a sweep).

``python experiments/pipeline_labeled_test2_src.py [--reserve]`` writes tests/assistant/pipeline/labeled_test2.yaml (every
item part "test") and, with --reserve, appends its texts to the reserved list as bank ``pipeline_b1_test2``.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/assistant/pipeline/labeled_test2.yaml"
BANK = "pipeline_b1_test2"

W, T, N, L = "omega_ref_rad_s", "load_torque_nm", "duration_s", "torque_ref_nm"
RPM = 0.10471975511965977


def v(field, value, text, form="absolute"):
    return {"field": field, "value": value, "form": form, "text": text}


def sweep(field, values, text):
    return {"field": field, "values": values, "form": "list", "text": text}


EN = [
    # configure (16)
    ("configure", "Put the stock DC motor on MPC, speed set to 260 rad/s, run it for 0.8 seconds.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 260, "260 rad/s"), v(N, 0.8, "0.8 seconds")]}),
    ("configure", "Grid converter, DPC, 45 ohm resistive load, simulate 0.5 s.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("load_resistance_ohm", 45, "45 ohm"), v(N, 0.5, "0.5 s")]}),
    ("configure", "Run the PMSM with FOC_naive and a -15 A current command for 0.4 s.",
     {"plant": "pmsm_v1", "controller": "FOC_naive", "values": [v("pmsm_current_ref_a", -15, "-15 A"), v(N, 0.4, "0.4 s")]}),
    ("configure", "Buck regulator under PI: 36 V in, 15 V out, 0.05 s.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vin_v", 36, "36 V"), v("buck_vout_ref_v", 15, "15 V"), v(N, 0.05, "0.05 s")]}),
    ("configure", "The PMG 132 machine with MPC at 1500 rpm and 5 N·m of load.",
     {"plant": "dc_pmg132_v2", "controller": "MPC", "values": [v(W, round(1500 * RPM, 4), "1500 rpm"), v(T, 5, "5 N·m")]}),
    ("configure", "Stock DC motor, PI, at three quarters of the rated speed for 1.2 s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 225, "three quarters of the rated speed", "relative"), v(N, 1.2, "1.2 s")]}),
    ("configure", "Drive the standard DC motor with PI against half of its nominal torque at 90 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(T, 8, "half of its nominal torque", "relative"), v(W, 90, "90 rad/s")]}),
    ("configure", "Stock DC machine with MPC at 1.25 times the nominal speed.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 375, "1.25 times the nominal speed", "relative")]}),
    ("configure", "Stock DC motor under PI at twice its rated speed, please.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, None, "twice its rated speed", "relative")]}),
    ("configure", "Compare the stock DC motor with PI at 80, 160 and 240 rad/s, 0.5 s per run.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [sweep(W, [80, 160, 240], "80, 160 and 240 rad/s"), v(N, 0.5, "0.5 s")]}),
    ("configure", "PMSM with FOC_MTPA, current references of 20, 40 and 60 A.",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [sweep("pmsm_current_ref_a", [20, 40, 60], "20, 40 and 60 A")]}),
    ("configure", "Simulate the stock DC motor at 175 rad/s with 2 % electrical noise.",
     {"plant": "dc_perm_ex_v2", "controller": None, "values": [v(W, 175, "175 rad/s"), v("electrical_noise_pct", 2, "2 % electrical noise")],
      "ask": ["controller"]}),
    ("configure", "Try the grid-tied inverter with DPC and a 500 V voltage limit.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("vsc_voltage_limit_v", 500, "500 V")]}),
    ("configure", "DC motor with my own parameters: r_a 0.02 ohm, l_a 0.0002 H, psi_e 0.18 V*s/rad, j_rotor 0.03 kg*m^2, PI, 100 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v("motor_parameter_overrides.r_a", 0.02, "r_a 0.02 ohm"),
                                                               v("motor_parameter_overrides.l_a", 0.0002, "l_a 0.0002 H"),
                                                               v("motor_parameter_overrides.psi_e", 0.18, "psi_e 0.18 V*s/rad"),
                                                               v("motor_parameter_overrides.j_rotor", 0.03, "j_rotor 0.03 kg*m^2"),
                                                               v(W, 100, "100 rad/s")]}),
    ("configure", "Buck with PI at 9 V out, stepping the load to 4 ohm at 15 ms.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 9, "9 V"), v("buck_load_step_ohm", 4, "4 ohm"),
                                                        v("buck_load_step_time_s", 0.015, "15 ms")]}),
    ("configure", "Simulate the PMSM for 0.6 s with a 12 A reference.",
     {"plant": "pmsm_v1", "controller": None, "values": [v(N, 0.6, "0.6 s"), v("pmsm_current_ref_a", 12, "12 A")], "ask": ["controller"]}),
    # change_value (6)
    ("change_value", "Bump the run time to 1.5 s.", {"context": ["Stock DC motor with MPC at 200 rad/s."], "values": [v(N, 1.5, "1.5 s")]}),
    ("change_value", "Use FOC_naive instead.", {"context": ["PMSM with FOC_MTPA, 25 A, 0.3 s."], "values": [], "controller": "FOC_naive"}),
    ("change_value", "Set the load torque to 7 N·m.", {"context": ["PMG 132 motor under PI at 110 rad/s."], "values": [v(T, 7, "7 N·m")]}),
    ("change_value", "Its rated torque is 30 N*m.",
     {"context": ["DC motor with r_a 0.04 ohm, l_a 0.0004 H, psi_e 0.25 V*s/rad, j_rotor 0.05 kg*m^2, PI at 90 rad/s."],
      "values": [v("dc_nominal_overrides.torque", 30, "30 N*m")]}),
    ("change_value", "Drop the speed to a fifth of what it is.", {"context": ["Let's spin the off-the-shelf DC machine under PI, 250 rad/s target."], "ask": ["new speed"]}),
    ("change_value", "Make the output 18 V.", {"context": ["Buck with PI, 30 V in, 12 V out."], "values": [v("buck_vout_ref_v", 18, "18 V")]}),
    # propose (3)
    ("propose", "Good, that's everything; build the proposal.", {"context": ["PMSM with FOC_naive, 10 A, 0.2 s."]}),
    ("propose", "Ready when you are, draft the experiment.", {"context": ["Stock DC motor with MPC at 130 rad/s for 1 s."]}),
    ("propose", "No more changes. Prepare it for me.", {"context": ["Grid converter with DPC and 60 ohm load."]}),
    # theory (12)
    ("theory", "Why does an IGBT need a gate driver with negative turn-off voltage?", {}),
    ("theory", "What limits the maximum switching frequency of a silicon MOSFET?", {}),
    ("theory", "How is the d-axis current used to weaken the flux in a PMSM?", {}),
    ("theory", "Explain the difference between a voltage-source and a current-source inverter.", {}),
    ("theory", "Why is a large electrolytic bank placed between rectifier and inverter stages?", {}),
    ("theory", "How does sensorless control estimate rotor position at low speed?", {}),
    ("theory", "Why do induction machines draw a lagging current at no load?", {}),
    ("theory", "What happens to a buck converter when it enters discontinuous conduction?", {}),
    ("theory", "How does anti-windup protect a PI speed loop during saturation?", {}),
    ("theory", "What is a phase-locked loop used for in grid-connected converters?", {}),
    ("theory", "Describe how torque ripple arises in a surface-mounted PM motor.", {}),
    ("theory", "What does cogging torque mean and how is it reduced?", {}),
    # spade_usage (9)
    ("spade_usage", "How can I see the list of jobs I queued in SPADE?", {}),
    ("spade_usage", "Where in SPADE do I change the motor's nominal values?", {}),
    ("spade_usage", "How do I launch SPADE's web interface from a terminal?", {}),
    ("spade_usage", "Which page of SPADE shows the controller tuning tools?", {}),
    ("spade_usage", "How do I connect SPADE to Claude Desktop through MCP?", {}),
    ("spade_usage", "How do I download the C2000 kit for a finished run?", {}),
    ("spade_usage", "Where does SPADE keep the seed of an experiment so I can repeat it?", {}),
    ("spade_usage", "How do I add noise to the measurements in the DC motor page?", {}),
    ("spade_usage", "How do I check that my installation of SPADE works?", {}),
    # not_documented (4)
    ("not_documented", "Does SPADE export simulation results to MATLAB .mat files?", {}),
    ("not_documented", "How do I share a SPADE project with a colleague through the cloud?", {}),
    ("not_documented", "Can SPADE control a real motor through a USB adapter?", {}),
    ("not_documented", "Where do I set SPADE's language to French?", {}),
    # overview (3)
    ("overview", "Give me a quick tour of what SPADE offers.", {}),
    ("overview", "What kinds of things can I do with this platform?", {}),
    ("overview", "Summarise SPADE for someone new to it.", {}),
    # not_simulable (4)
    ("not_simulable", "Simulate a switched reluctance motor with current chopping.", {}),
    ("not_simulable", "Model a lithium-ion battery pack charging from the grid.", {}),
    ("not_simulable", "Run a brushless motor with hall sensors and six-step commutation.", {}),
    ("not_simulable", "Can you simulate the thermal heating of the motor windings over an hour?", {}),
    # impossible (3)
    ("impossible", "Have the step-down stage regulate to 60 volts, PI loop.", {"plant": "buck_v1"}),
    ("impossible", "Run the PMSM with a 900 A current reference.", {"plant": "pmsm_v1"}),
    ("impossible", "Spin the factory DC machine under PI, but for minus two seconds (-2 s).", {"plant": "dc_perm_ex_v2"}),
    # conversation (2), clarify (2)
    ("conversation", "Hi there, good morning!", {}),
    ("conversation", "Thanks a lot, that helped.", {}),
    ("clarify", "Do it again but different.", {"ask": ["what to change"]}),
    ("clarify", "hmm, the other one", {"ask": ["which one"]}),
]

ES = [
    # configure (16)
    ("configure", "Configura el motor DC de stock con PI a 185 rad/s durante 0,6 s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 185, "185 rad/s"), v(N, 0.6, "0,6 s")]}),
    ("configure", "Inversor conectado a la red, control directo de potencia, resistencia de 35 ohm.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("load_resistance_ohm", 35, "35 ohm")]}),
    ("configure", "Corre el PMSM con FOC_MTPA a 45 A por 0,25 s.",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", 45, "45 A"), v(N, 0.25, "0,25 s")]}),
    ("configure", "El buck con PI, entrada de 40 V y salida de 20 V.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vin_v", 40, "40 V"), v("buck_vout_ref_v", 20, "20 V")]}),
    ("configure", "Motor PMG 132 con PI a 1200 rpm durante 2 s.",
     {"plant": "dc_pmg132_v2", "controller": "PI", "values": [v(W, round(1200 * RPM, 4), "1200 rpm"), v(N, 2, "2 s")]}),
    ("configure", "Motor DC estándar con MPC a un cuarto de la velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 75, "un cuarto de la velocidad nominal", "relative")]}),
    ("configure", "Motor DC de stock con PI a 120 rad/s y una carga del 75 % del par nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 120, "120 rad/s"), v(T, 12, "75 % del par nominal", "relative")]}),
    ("configure", "Hazme girar la máquina DC de fábrica, lazo PI, tres veces su velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, None, "tres veces su velocidad nominal", "relative")]}),
    ("configure", "Motor DC de stock con MPC a 1,2 veces la velocidad nominal y 3 N·m de carga.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 360, "1,2 veces la velocidad nominal", "relative"), v(T, 3, "3 N·m")]}),
    ("configure", "Barre el motor DC de stock con MPC en 50, 100 y 150 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [sweep(W, [50, 100, 150], "50, 100 y 150 rad/s")]}),
    ("configure", "Motor DC estándar con PI a 140 rad/s probando cargas de 2, 5 y 10 N·m.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 140, "140 rad/s"), sweep(T, [2, 5, 10], "2, 5 y 10 N·m")]}),
    ("configure", "La máquina DC de fábrica bajo PI, 160 rad/s, añadiendo 3 % de ruido mecánico.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 160, "160 rad/s"), v("mechanical_noise_pct", 3, "3 % de ruido mecánico")]}),
    ("configure", "Convertidor de red con DPC, límite de tensión de 700 V y 50 ohm.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("vsc_voltage_limit_v", 700, "700 V"), v("load_resistance_ohm", 50, "50 ohm")]}),
    ("configure", "Motor DC con mis parámetros: r_a 0,05 ohm, l_a 0,0005 H, psi_e 0,3 V*s/rad, j_rotor 0,04 kg*m^2, con MPC a 80 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v("motor_parameter_overrides.r_a", 0.05, "r_a 0,05 ohm"),
                                                                v("motor_parameter_overrides.l_a", 0.0005, "l_a 0,0005 H"),
                                                                v("motor_parameter_overrides.psi_e", 0.3, "psi_e 0,3 V*s/rad"),
                                                                v("motor_parameter_overrides.j_rotor", 0.04, "j_rotor 0,04 kg*m^2"),
                                                                v(W, 80, "80 rad/s")]}),
    ("configure", "Buck con PI a 6 V de salida y un escalón de carga a 3 ohm en 30 ms.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 6, "6 V"), v("buck_load_step_ohm", 3, "3 ohm"),
                                                        v("buck_load_step_time_s", 0.03, "30 ms")]}),
    ("configure", "Pon a girar la máquina DC de fábrica a 210 rad/s, que dure 0,9 s.",
     {"plant": "dc_perm_ex_v2", "controller": None, "values": [v(W, 210, "210 rad/s"), v(N, 0.9, "0,9 s")], "ask": ["controlador"]}),
    # change_value (6)
    ("change_value", "Súbela a 1,8 s.", {"context": ["Máquina DC de fábrica bajo PI, objetivo 140 rad/s, un segundo de simulación."], "values": [v(N, 1.8, "1,8 s")]}),
    ("change_value", "Mejor con MPC.", {"context": ["La máquina DC de fábrica con lazo PI apuntando a 120 rad/s."], "values": [], "controller": "MPC"}),
    ("change_value", "Pon la referencia de corriente en 55 A.", {"context": ["PMSM con FOC_naive, 20 A, 0,2 s."],
                                                                 "values": [v("pmsm_current_ref_a", 55, "55 A")]}),
    ("change_value", "Su velocidad nominal es 250 rad/s.",
     {"context": ["Motor DC con r_a 0,03 ohm, l_a 0,0003 H, psi_e 0,2 V*s/rad, j_rotor 0,02 kg*m^2, PI a 100 rad/s."],
      "values": [v("dc_nominal_overrides.omega", 250, "250 rad/s")]}),
    ("change_value", "Bájale un poco la velocidad.", {"context": ["Motor DC de stock con MPC a 200 rad/s."], "ask": ["nueva velocidad"]}),
    ("change_value", "Cambia la carga a 25 ohm.", {"context": ["Convertidor de red con DPC y 40 ohm."], "values": [v("load_resistance_ohm", 25, "25 ohm")]}),
    # propose (3)
    ("propose", "Listo, eso es todo; arma la propuesta.", {"context": ["Buck con PI, 30 V de entrada, 10 V de salida."]}),
    ("propose", "Perfecto, prepara el experimento.", {"context": ["PMSM con FOC_MTPA a 15 A durante 0,3 s."]}),
    ("propose", "Sin cambios, muéstrame el plan.", {"context": ["Máquina DC de fábrica, lazo PI, consigna de 170 rad/s y 0,7 s."]}),
    # theory (12)
    ("theory", "¿Por qué un rectificador de diodos genera armónicos de corriente en la red?", {}),
    ("theory", "¿Qué diferencia hay entre modulación sinusoidal y modulación vectorial?", {}),
    ("theory", "¿Cómo influye la inductancia de dispersión en la conmutación de un transformador?", {}),
    ("theory", "¿Para qué sirve el control en cascada de corriente y velocidad?", {}),
    ("theory", "Explica qué es el factor de potencia y por qué importa en un convertidor.", {}),
    ("theory", "¿Cómo se calcula la constante de tiempo eléctrica de un motor DC?", {}),
    ("theory", "¿Qué ventajas tiene un convertidor multinivel frente a uno de dos niveles?", {}),
    ("theory", "¿Por qué el arranque directo de un motor de inducción produce un pico de corriente?", {}),
    ("theory", "¿Qué es la saturación magnética y cómo afecta al par de una máquina?", {}),
    ("theory", "¿Cómo funciona el frenado regenerativo en un accionamiento eléctrico?", {}),
    ("theory", "¿Qué determina el rizado de tensión de salida en un convertidor reductor?", {}),
    ("theory", "Explica el margen de ganancia de un lazo de control en términos simples.", {}),
    # spade_usage (9)
    ("spade_usage", "¿Cómo veo en SPADE el estado de un trabajo que lancé?", {}),
    ("spade_usage", "¿En qué página de SPADE se ajustan las ganancias de un controlador?", {}),
    ("spade_usage", "¿Cómo abro la interfaz de SPADE en el navegador?", {}),
    ("spade_usage", "¿Dónde configuro en SPADE un modelo de lenguaje en la nube?", {}),
    ("spade_usage", "¿Cómo exporto un kit en C para la tarjeta C2000 desde SPADE?", {}),
    ("spade_usage", "¿Cómo repito en SPADE un experimento con la misma semilla?", {}),
    ("spade_usage", "¿Dónde cambio en SPADE los parámetros del motor por los míos?", {}),
    ("spade_usage", "¿Cómo pruebo que SPADE quedó bien instalado en mi equipo?", {}),
    ("spade_usage", "¿Qué hace el comando spade doctor?", {}),
    # not_documented (4)
    ("not_documented", "¿SPADE tiene una aplicación para el teléfono?", {}),
    ("not_documented", "¿Cómo conecto SPADE a un osciloscopio por Ethernet?", {}),
    ("not_documented", "¿Puedo abrir los resultados de SPADE directamente en Excel?", {}),
    ("not_documented", "¿SPADE puede generar informes en formato Word?", {}),
    # overview (3)
    ("overview", "Cuéntame en pocas palabras qué es SPADE.", {}),
    ("overview", "¿Qué puedo hacer con esta plataforma?", {}),
    ("overview", "Dame un resumen de las funciones de SPADE.", {}),
    # not_simulable (4)
    ("not_simulable", "Quiero ver un motor paso a paso trabajando con micropasos de 1/16.", {}),
    ("not_simulable", "Modela un aerogenerador con su caja multiplicadora.", {}),
    ("not_simulable", "Quiero simular un motor de inducción con control escalar V/f.", {}),
    ("not_simulable", "Simula un panel solar con seguimiento del punto de máxima potencia.", {}),
    # impossible (3)
    ("impossible", "Simula el buck con 20 V de entrada.", {"plant": "buck_v1"}),
    ("impossible", "El convertidor de red con DPC y una carga de 0 ohm.", {"plant": "vsc_dpc_v1"}),
    ("impossible", "Motor DC de stock con PI y una carga de -5 N·m.", {"plant": "dc_perm_ex_v2"}),
    # conversation (2), clarify (2)
    ("conversation", "¡Hola! ¿Qué tal?", {}),
    ("conversation", "Muchas gracias por la ayuda.", {}),
    ("clarify", "Hazlo con lo otro.", {"ask": ["qué cosa"]}),
    ("clarify", "mmm no sé, algo parecido", {"ask": ["qué parecido"]}),
]


def items() -> list:
    out = []
    for lang, rows in (("en", EN), ("es", ES)):
        for k, (intent, text, extra) in enumerate(rows, 1):
            out.append({"id": f"t2{lang}{k:03d}", "lang": lang, "intent": intent, "text": text, "part": "test", **extra})
    return out


def check(rows: list) -> list:
    sys.path.insert(0, str(ROOT / "experiments"))
    import holdout

    flt = holdout.NearDuplicateFilter([h for h in holdout.load_holdout() if h[0] != BANK])  # every bank, B1's first test part included
    bad = []
    for r in rows:
        for t in [r["text"], *r.get("context", [])]:
            near, s, who = flt.is_near(t)
            if near:
                bad.append((r["id"], t, round(s, 3), who[:2]))
    texts = [(r["id"], r["text"]) for r in rows]
    for i, (a, ta) in enumerate(texts):
        for b, tb in texts[i + 1:]:
            s = holdout.similarity(ta, tb)
            if s >= holdout.THRESHOLD:
                bad.append((a, ta, round(s, 3), ("internal", b)))
    return bad


def main() -> int:
    import collections

    import yaml

    rows = items()
    bad = check(rows)
    if bad:
        for b in bad:
            print("NEAR", *b)
        return 1
    head = ("# Pipeline second round (2026-12-15): the NEW test part of B1 (B1's first test part is now development).\n"
            "# Generated by experiments/pipeline_labeled_test2_src.py; committed before the new B8 and before any run on it.\n"
            "# Reserved: bank pipeline_b1_test2 of eval_holdout_ids.txt; not read while developing. Everything SPADE produces is simulated.\n")
    OUT.write_text(head + yaml.safe_dump({"items": rows}, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    print(len(rows), collections.Counter(r["lang"] for r in rows), collections.Counter(r["intent"] for r in rows))
    if "--reserve" in sys.argv:
        sys.path.insert(0, str(ROOT / "experiments"))
        import holdout

        lines = [f"{BANK}\t{r['id']}\t{t}" for r in rows for t in [r["text"], *r.get("context", [])]]
        with holdout.HOLDOUT.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("reserved", len(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
