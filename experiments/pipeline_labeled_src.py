"""B1 (PLAN_V040): the labeled request set of the pipeline engine, written before any router or extractor code.

Every text below was written for this set by Claude Code on 2026-12-14. **Declared:** the author knows the earlier banks
(F1.11–F1.13, robustness v1–v8, the platform set, PLAN_V040 A1/A3) and the AI-N findings. Each text is checked against
every reserved text with the near-duplicate filter (`experiments/holdout.py`, 5-gram Jaccard >= 0.55) and against the
other texts of this set; a text that is too close is rewritten here, never dropped silently.

Labels:
- ``intent``: theory, spade_usage, overview, configure, propose, change_value, not_simulable, impossible, not_documented,
  conversation, clarify (``DESIGN_pipeline.md`` §1.1; ``confirm`` is never an LLM label and is not in this set).
- ``values`` (configure / change_value): {field, value (in the field's unit), form: absolute | relative, text}. A relative
  value of the stock DC motor ``dc_perm_ex_v2`` is resolved with its rating (speed 300 rad/s, torque 16 N*m; speed limit
  400 rad/s); ``value: null`` means SPADE must ask (beyond a limit, or no rating to resolve it).
- ``ask``: the quantities SPADE must ask about (ambiguous or missing): a list of short names.
- ``context``: earlier user turns of a 2–4-turn conversation; the label is for the last text.
- ``typo``: the text has spelling mistakes on purpose.

`python experiments/pipeline_labeled_src.py` writes tests/assistant/pipeline/labeled.yaml (60/40 dev/test split,
stratified by intent and language, seed 20261214) and appends the test texts to the reserved list (bank pipeline_b1).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261214
OUT = ROOT / "tests/assistant/pipeline/labeled.yaml"

W, T, N, L = "omega_ref_rad_s", "load_torque_nm", "duration_s", "torque_ref_nm"
RPM = 0.10471975511965977


def v(field, value, text, form="absolute"):
    return {"field": field, "value": value, "form": form, "text": text}


# (intent, text, extra) — English
EN = [
    # --- configure: complete or partial, absolute values -----------------------------------------------------------
    ("configure", "Set up the stock DC motor with a PI controller, speed reference 220 rad/s, for 2 seconds.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 220, "220 rad/s"), v(N, 2, "2 seconds")]}),
    ("configure", "I'd like to run the permanent-magnet DC machine under MPC at 1800 rpm.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, round(1800 * RPM, 4), "1800 rpm")]}),
    ("configure", "Buck converter, PI, output reference 5 V from a 12 V input, please.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 5, "5 V"), v("buck_vin_v", 12, "12 V")]}),
    ("configure", "Can you configure the PMSM with MTPA field-oriented control and a 6 A current reference?",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", 6, "6 A")]}),
    ("configure", "Prepare a run of the grid converter with direct power control, 30 ohm load.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("load_resistance_ohm", 30, "30 ohm")]}),
    ("configure", "DC motor, PI, 140 rad/s with 9 N·m of load torque, 1.5 s simulation.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 140, "140 rad/s"), v(T, 9, "9 N·m"), v(N, 1.5, "1.5 s")]}),
    ("configure", "Simulate the buck stage at 3.3 volts output with a load step to 8 ohm at 20 ms.",
     {"plant": "buck_v1", "controller": None, "values": [v("buck_vout_ref_v", 3.3, "3.3 volts"), v("buck_load_step_ohm", 8, "8 ohm"),
                                                        v("buck_load_step_time_s", 0.02, "20 ms")], "ask": ["controller"]}),
    ("configure", "Let's try the PMG132 DC drive with PI and a torque reference of 4 Nm.",
     {"plant": "dc_pmg132_v2", "controller": "PI", "values": [v(L, 4, "4 Nm")]}),
    ("configure", "Run the naive FOC on the synchronous motor for 0.3 s.",
     {"plant": "pmsm_v1", "controller": "FOC_naive", "values": [v(N, 0.3, "0.3 s")]}),
    ("configure", "Configure the voltage source converter: 230 V reference magnitude, 50 Hz grid.",
     {"plant": "vsc_dpc_v1", "controller": None, "values": [v("reference_magnitude_v", 230, "230 V"),
                                                           v("reference_omega_rad_s", 314.1593, "50 Hz")], "ask": ["controller"]}),
    ("configure", "Please simulate the stock DC motor with PI, 2 % electrical noise, 100 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v("electrical_noise_pct", 2, "2 %"), v(W, 100, "100 rad/s")]}),
    ("configure", "I need a simulation of the DC motor fed from 48 V under model predictive control.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v("dc_supply_v", 48, "48 V")]}),
    ("configure", "I need some motor running, any kind.", {"plant": None, "ask": ["plant"]}),
    ("configure", "Set the buck converter to deliver 9 V.", {"plant": "buck_v1", "values": [v("buck_vout_ref_v", 9, "9 V")], "ask": ["controller"]}),
    ("configure", "I want to see the PMSM running.", {"plant": "pmsm_v1", "ask": ["controller"]}),
    ("configure", "Use the stock DC machine with the PI loop and keep the defaults.", {"plant": "dc_perm_ex_v2", "controller": "PI"}),
    # relative values
    ("configure", "Drive the stock DC motor under PI at a third of its rated speed.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 100, "a third of its rated speed", "relative")]}),
    ("configure", "Stock DC motor, MPC, spin it at 45 % of nominal speed with no load.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 135, "45 % of nominal speed", "relative"), v(T, 0, "no load")]}),
    ("configure", "Run the PI-controlled stock DC motor at 1.25 times its nominal speed.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 375, "1.25 times its nominal speed", "relative")]}),
    ("configure", "Stock DC motor with PI, load it with 150 % of rated torque.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(T, 24, "150 % of rated torque", "relative")]}),
    ("configure", "Stock DC motor with MPC at double the nominal speed.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, None, "double the nominal speed", "relative")], "ask": ["speed above limit"]}),
    ("configure", "PMSM with MTPA at half its rated current.",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", None, "half its rated current", "relative")], "ask": ["rated current"]}),
    # typos
    ("configure", "simualte the stok dc motr with PI at 90 rad/s pls",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 90, "90 rad/s")], "typo": True}),
    ("configure", "buck convertr with PI, vout 6V, vin 15V",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 6, "6V"), v("buck_vin_v", 15, "15V")], "typo": True}),
    ("configure", "run pmsm foc mtpa curent ref 3 amps",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", 3, "3 amps")], "typo": True}),
    # ambiguous
    ("clarify", "Simulate it with 50 V.", {"ask": ["plant", "which voltage"]}),
    ("configure", "Run the stock DC motor with PI and a 0.2 setting.", {"plant": "dc_perm_ex_v2", "controller": "PI", "ask": ["which field 0.2 is"]}),
    ("configure", "Grid inverter, please, with the reference set to 400 V.",
     {"plant": "vsc_dpc_v1", "ask": ["peak or RMS, phase or line"], "values": []}),
    # --- propose ---------------------------------------------------------------------------------------------------
    ("propose", "That's all, go ahead and propose the experiment.", {"context": ["Stock DC motor with PI at 120 rad/s."]}),
    ("propose", "Looks complete. Show me the plan.", {"context": ["Buck converter with PI, 5 V out, 12 V in."]}),
    ("propose", "Nothing else to add, prepare it.", {"context": ["PMSM with naive FOC, 2 A current reference, 0.5 s."]}),
    ("propose", "OK, put together the run with those settings.", {"context": ["Grid converter with DPC and a 25 ohm load."]}),
    # --- change_value (follow-ups) --------------------------------------------------------------------------------
    ("change_value", "Make it 0.8 s instead.", {"context": ["Spin the factory DC drive using PI, 120 rad/s, one-second run."], "values": [v(N, 0.8, "0.8 s")]}),
    ("change_value", "Change the speed to 2000 rpm.", {"context": ["DC motor, MPC, 100 rad/s."], "values": [v(W, round(2000 * RPM, 4), "2000 rpm")]}),
    ("change_value", "Actually, use 10 ohm for the load.", {"context": ["Buck stage, PI loop, regulate five volts out."], "values": [v("load_resistance_ohm", 10, "10 ohm")]}),
    ("change_value", "Lower the load to a quarter of rated torque.",
     {"context": ["Stock DC motor with PI at 150 rad/s and 12 N·m load."], "values": [v(T, 4, "a quarter of rated torque", "relative")]}),
    ("change_value", "Switch the controller to MPC.", {"context": ["Stock DC motor with PI at 150 rad/s."], "values": [], "controller": "MPC"}),
    ("change_value", "Make it faster.", {"context": ["Stock DC motor with PI at 150 rad/s."], "ask": ["new speed"]}),
    ("change_value", "Raise the current reference to 8 A.", {"context": ["PMSM with MTPA FOC, 4 A."], "values": [v("pmsm_current_ref_a", 8, "8 A")]}),
    ("change_value", "and set the noise to 1 percent",
     {"context": ["DC motor with PI at 80 rad/s.", "Add a load of 5 N·m."], "values": [v("electrical_noise_pct", 1, "1 percent")]}),
    ("change_value", "Use 24 V for the input then.", {"context": ["Buck converter with PI, 5 V output."], "values": [v("buck_vin_v", 24, "24 V")]}),
    ("change_value", "Shorten the run to 300 ms.", {"context": ["Grid converter with DPC, 50 ohm."], "values": [v(N, 0.3, "300 ms")]}),
    # --- theory ----------------------------------------------------------------------------------------------------
    ("theory", "What is back-EMF in a DC machine?", {}),
    ("theory", "Why does a PI controller remove steady-state error?", {}),
    ("theory", "Explain maximum torque per ampere in simple terms.", {}),
    ("theory", "What does the duty cycle mean in a buck converter?", {}),
    ("theory", "How does field-oriented control decouple flux and torque?", {}),
    ("theory", "What is the difference between peak and RMS voltage?", {}),
    ("theory", "Why do we need a dead time in an inverter leg?", {}),
    ("theory", "What is integrator windup and how is it avoided?", {}),
    ("theory", "How does model predictive control choose the next input?", {}),
    ("theory", "What limits the bandwidth of a current loop?", {}),
    ("theory", "what is a phase locked loop for", {"typo": True}),
    ("theory", "Explain the Park transformation.", {}),
    ("theory", "Why does an inductor resist changes of current?", {}),
    ("theory", "What is direct power control in grid converters?", {}),
    ("theory", "What happens to a motor's torque when flux is weakened?", {}),
    ("theory", "How is the time constant of an RL circuit defined?", {}),
    ("theory", "wat is overshoot in a step responce", {"typo": True}),
    ("theory", "Why does a drive need a big capacitor between rectifier and inverter?", {}),
    ("theory", "Why do switching losses grow with frequency?", {}),
    ("theory", "What does continuous conduction mode mean?", {}),
    # --- spade_usage -----------------------------------------------------------------------------------------------
    ("spade_usage", "How do I export the results of a run from SPADE?", {}),
    ("spade_usage", "Where can I see the runs I launched earlier?", {}),
    ("spade_usage", "How do I change the plant in the GUI?", {}),
    ("spade_usage", "How can I compare two runs side by side in SPADE?", {}),
    ("spade_usage", "How do I start the SPADE graphical interface?", {}),
    ("spade_usage", "Where do I set the simulation duration in the page?", {}),
    ("spade_usage", "How do I use SPADE from Claude Code through MCP?", {}),
    ("spade_usage", "Can I run SPADE from the command line? How?", {}),
    ("spade_usage", "how do i tune a controller with spade", {"typo": True}),
    ("spade_usage", "Where are the plots of a finished experiment?", {}),
    ("spade_usage", "How do I pick a cloud model for the assistant?", {}),
    ("spade_usage", "How do I add my own motor parameters in SPADE?", {}),
    # --- overview --------------------------------------------------------------------------------------------------
    ("overview", "What is SPADE?", {}),
    ("overview", "What can this platform simulate?", {}),
    ("overview", "Give me a quick tour of what you can do.", {}),
    ("overview", "Which plants and controllers does SPADE include?", {}),
    ("overview", "who are you and what is this tool for", {"typo": True}),
    # --- not_simulable / impossible --------------------------------------------------------------------------------
    ("not_simulable", "Simulate a wind turbine with a doubly-fed induction generator.", {}),
    ("not_simulable", "Can you run a switched reluctance motor?", {}),
    ("not_simulable", "Model the battery pack of an electric car.", {}),
    ("not_simulable", "Simulate a flyback converter with 3 outputs.", {}),
    ("not_simulable", "I want a thermal simulation of the motor windings.", {}),
    ("not_simulable", "Run an induction motor with V/f control.", {}),
    ("not_simulable", "Simulate a stepper motor in microstepping.", {}),
    ("impossible", "Run the stock DC motor at 50000 rad/s.", {"plant": "dc_perm_ex_v2", "values": [v(W, 50000, "50000 rad/s")]}),
    ("impossible", "Make the buck converter output 30 V from a 12 V input.", {"plant": "buck_v1"}),
    ("impossible", "Simulate the PMSM for minus two seconds.", {"plant": "pmsm_v1"}),
    ("impossible", "Set a load of 500 N·m on the stock DC motor.", {"plant": "dc_perm_ex_v2"}),
    ("impossible", "Simulate the grid converter at 0 ohm load.", {"plant": "vsc_dpc_v1"}),
    # --- not_documented --------------------------------------------------------------------------------------------
    ("not_documented", "Does SPADE have a hardware-in-the-loop mode with dSPACE?", {}),
    ("not_documented", "How do I enable SPADE's fault injection module?", {}),
    ("not_documented", "Where is the SPADE setting for multi-motor coordination?", {}),
    ("not_documented", "Can SPADE generate C code for my microcontroller?", {}),
    ("not_documented", "What does SPADE's 'turbo solver' option do?", {}),
    ("not_documented", "How do I log in to SPADE's cloud dashboard?", {}),
    # --- conversation ----------------------------------------------------------------------------------------------
    ("conversation", "Hi there!", {}),
    ("conversation", "Thanks, that was helpful.", {}),
    ("conversation", "Good morning.", {}),
    ("conversation", "Great, thank you!", {"context": ["What is back-EMF?"]}),
    # --- clarify ---------------------------------------------------------------------------------------------------
    ("clarify", "Do the thing from before.", {}),
    ("clarify", "Hmm, not sure.", {}),
    ("clarify", "What about the other one?", {}),
    ("clarify", "faster", {}),
]

# Spanish (written separately, not translations of the English texts)
ES = [
    ("configure", "Configura el motor DC de stock con control PI a 260 rad/s durante 1,5 segundos.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 260, "260 rad/s"), v(N, 1.5, "1,5 segundos")]}),
    ("configure", "Quiero el motor de imanes permanentes DC con MPC a 1200 rpm.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, round(1200 * RPM, 4), "1200 rpm")]}),
    ("configure", "Simula el convertidor reductor con PI: salida de 12 V con entrada de 24 V.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 12, "12 V"), v("buck_vin_v", 24, "24 V")]}),
    ("configure", "Arma una corrida del PMSM con FOC MTPA y una corriente de referencia de 5 A.",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", 5, "5 A")]}),
    ("configure", "Prepara el convertidor conectado a red con DPC y una carga de 40 ohm.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("load_resistance_ohm", 40, "40 ohm")]}),
    ("configure", "Motor DC, control PI, 180 rad/s y 6 N·m de par de carga, simulación de 2 s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 180, "180 rad/s"), v(T, 6, "6 N·m"), v(N, 2, "2 s")]}),
    ("configure", "Simula el buck con 1,8 V de salida y un escalón de carga a 4 ohm en 10 ms.",
     {"plant": "buck_v1", "controller": None, "values": [v("buck_vout_ref_v", 1.8, "1,8 V"), v("buck_load_step_ohm", 4, "4 ohm"),
                                                        v("buck_load_step_time_s", 0.01, "10 ms")], "ask": ["controller"]}),
    ("configure", "Probemos el accionamiento PMG132 con PI y referencia de par de 3 Nm.",
     {"plant": "dc_pmg132_v2", "controller": "PI", "values": [v(L, 3, "3 Nm")]}),
    ("configure", "Corre el FOC simple en el motor síncrono por 0,4 s.",
     {"plant": "pmsm_v1", "controller": "FOC_naive", "values": [v(N, 0.4, "0,4 s")]}),
    ("configure", "Configura el VSC: magnitud de referencia 220 V y red de 60 Hz.",
     {"plant": "vsc_dpc_v1", "controller": None, "values": [v("reference_magnitude_v", 220, "220 V"),
                                                           v("reference_omega_rad_s", 376.9911, "60 Hz")], "ask": ["controller"]}),
    ("configure", "Simula el motor DC de stock con PI, 3 % de ruido eléctrico y 110 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v("electrical_noise_pct", 3, "3 %"), v(W, 110, "110 rad/s")]}),
    ("configure", "Necesito simular el motor DC alimentado con 36 V bajo control predictivo.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v("dc_supply_v", 36, "36 V")]}),
    ("configure", "Simula un motor.", {"plant": None, "ask": ["plant"]}),
    ("configure", "Pon el reductor a entregar 7 V.", {"plant": "buck_v1", "values": [v("buck_vout_ref_v", 7, "7 V")], "ask": ["controller"]}),
    ("configure", "Quiero ver funcionando el motor síncrono de imanes.", {"plant": "pmsm_v1", "ask": ["controller"]}),
    ("configure", "Usa la máquina DC de stock con el lazo PI y deja los valores por defecto.", {"plant": "dc_perm_ex_v2", "controller": "PI"}),
    # relativos
    ("configure", "Haz girar el motor DC de stock con PI a un tercio de su velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 100, "un tercio de su velocidad nominal", "relative")]}),
    ("configure", "Que el motor DC de fábrica, bajo MPC, ande al 55 % de lo nominal en velocidad y en vacío.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 165, "55 % de la velocidad nominal", "relative"), v(T, 0, "sin carga")]}),
    ("configure", "Lleva el motor DC de stock con PI a 1,3 veces su velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 390, "1,3 veces su velocidad nominal", "relative")]}),
    ("configure", "Motor DC de stock con PI, cárgalo con el 125 % del par nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(T, 20, "125 % del par nominal", "relative")]}),
    ("configure", "Pide al predictivo que lleve el DC de fábrica al triple de su velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, None, "triple de la velocidad nominal", "relative")], "ask": ["velocidad sobre el límite"]}),
    ("configure", "PMSM con MTPA a la mitad de su corriente nominal.",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", None, "la mitad de su corriente nominal", "relative")], "ask": ["corriente nominal"]}),
    # errores de tipeo
    ("configure", "simula el motr dc de stok con pi a 95 rad/s porfa",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 95, "95 rad/s")], "typo": True}),
    ("configure", "conversor buk con PI, vout 4V y vin 10V",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 4, "4V"), v("buck_vin_v", 10, "10V")], "typo": True}),
    ("configure", "corre el pmsm foc mtpa con corrinte de 2 amperes",
     {"plant": "pmsm_v1", "controller": "FOC_MTPA", "values": [v("pmsm_current_ref_a", 2, "2 amperes")], "typo": True}),
    # ambiguos
    ("clarify", "Simúlalo con 70 V.", {"ask": ["planta", "qué tensión"]}),
    ("configure", "Corre el motor DC de stock con PI y un ajuste de 0,3.", {"plant": "dc_perm_ex_v2", "controller": "PI", "ask": ["qué campo es 0,3"]}),
    ("configure", "Simula el VSC con una referencia de 380 V.", {"plant": "vsc_dpc_v1", "ask": ["pico o eficaz, fase o línea"], "values": []}),
    # --- propose ---------------------------------------------------------------------------------------------------
    ("propose", "Eso es todo, propón el experimento.", {"context": ["Motor DC de stock con PI a 130 rad/s."]}),
    ("propose", "Está completo. Muéstrame el plan.", {"context": ["Reductor con PI, 5 V de salida y 15 V de entrada."]}),
    ("propose", "No tengo nada más que agregar, prepáralo.", {"context": ["PMSM con FOC simple, 3 A de referencia, 0,5 s."]}),
    ("propose", "Bien, arma la corrida con esos ajustes.", {"context": ["Convertidor de red con DPC y carga de 35 ohm."]}),
    # --- change_value ----------------------------------------------------------------------------------------------
    ("change_value", "Mejor que dure 0,6 s.", {"context": ["El accionamiento DC de fábrica con PI, 120 rad/s, corrida de un segundo."], "values": [v(N, 0.6, "0,6 s")]}),
    ("change_value", "Cambia la velocidad a 1500 rpm.", {"context": ["Motor DC con MPC a 100 rad/s."], "values": [v(W, round(1500 * RPM, 4), "1500 rpm")]}),
    ("change_value", "En realidad usa 12 ohm de carga.", {"context": ["Corre el reductor con PI a 5 V."], "values": [v("load_resistance_ohm", 12, "12 ohm")]}),
    ("change_value", "Baja la carga a la mitad del par nominal.",
     {"context": ["Motor DC de stock con PI a 150 rad/s y 12 N·m de carga."], "values": [v(T, 8, "la mitad del par nominal", "relative")]}),
    ("change_value", "Cambia el controlador a MPC.", {"context": ["Motor DC de stock con PI a 150 rad/s."], "values": [], "controller": "MPC"}),
    ("change_value", "Que gire con más velocidad, sin decirte cuánto.", {"context": ["Motor DC de stock con PI a 150 rad/s."], "ask": ["nueva velocidad"]}),
    ("change_value", "Sube la corriente de referencia a 7 A.", {"context": ["PMSM con FOC MTPA, 4 A."], "values": [v("pmsm_current_ref_a", 7, "7 A")]}),
    ("change_value", "y pon el ruido en 2 por ciento",
     {"context": ["Motor DC con PI a 80 rad/s.", "Agrega una carga de 5 N·m."], "values": [v("electrical_noise_pct", 2, "2 por ciento")]}),
    ("change_value", "Entonces usa 30 V de entrada.", {"context": ["Reductor con PI, salida de 5 V."], "values": [v("buck_vin_v", 30, "30 V")]}),
    ("change_value", "Acorta la simulación a 250 ms.", {"context": ["Convertidor de red con DPC, 50 ohm."], "values": [v(N, 0.25, "250 ms")]}),
    # --- theory ----------------------------------------------------------------------------------------------------
    ("theory", "¿Qué es la fuerza contraelectromotriz en una máquina DC?", {}),
    ("theory", "¿Por qué un controlador PI elimina el error en régimen permanente?", {}),
    ("theory", "Explícame el control de máximo par por amperio de forma sencilla.", {}),
    ("theory", "¿Qué significa el ciclo de trabajo en un convertidor reductor?", {}),
    ("theory", "¿Cómo desacopla el control vectorial el flujo y el par?", {}),
    ("theory", "¿Cuál es la diferencia entre tensión de pico y tensión eficaz?", {}),
    ("theory", "¿Para qué sirve el tiempo muerto en una rama de inversor?", {}),
    ("theory", "¿Qué es el windup del integrador y cómo se evita?", {}),
    ("theory", "¿Cómo elige el control predictivo la siguiente acción?", {}),
    ("theory", "¿De qué depende qué tan rápido puede ser el lazo interno de corriente?", {}),
    ("theory", "para q sirve un pll", {"typo": True}),
    ("theory", "Explica la transformada de Park.", {}),
    ("theory", "¿Por qué una bobina se opone a los cambios de corriente?", {}),
    ("theory", "¿Qué es el control directo de potencia en convertidores de red?", {}),
    ("theory", "¿Qué le pasa al par de un motor cuando se debilita el campo?", {}),
    ("theory", "¿Cómo se define la constante de tiempo de un circuito RL?", {}),
    ("theory", "q es el sobrepaso en una respuesta al escalon", {"typo": True}),
    ("theory", "¿Qué función cumple el condensador del bus DC?", {}),
    ("theory", "¿Por qué crecen las pérdidas de conmutación con la frecuencia?", {}),
    ("theory", "Cuando la corriente de la bobina nunca llega a cero, ¿cómo se llama ese régimen?", {}),
    # --- spade_usage -----------------------------------------------------------------------------------------------
    ("spade_usage", "Quiero bajar a mi computador los datos de una simulación hecha en SPADE, ¿cómo?", {}),
    ("spade_usage", "¿Dónde veo las corridas que lancé antes?", {}),
    ("spade_usage", "¿Cómo cambio la planta en la interfaz gráfica?", {}),
    ("spade_usage", "¿Cómo comparo dos corridas lado a lado en SPADE?", {}),
    ("spade_usage", "¿Cómo inicio la interfaz gráfica de SPADE?", {}),
    ("spade_usage", "¿Dónde fijo la duración de la simulación en la página?", {}),
    ("spade_usage", "¿Cómo uso SPADE desde Claude Code con MCP?", {}),
    ("spade_usage", "¿Puedo usar SPADE desde la terminal? ¿Cómo?", {}),
    ("spade_usage", "como sintonizo un controlador con spade", {"typo": True}),
    ("spade_usage", "¿Dónde quedan los gráficos de un experimento terminado?", {}),
    ("spade_usage", "¿Cómo elijo un modelo en la nube para el asistente?", {}),
    ("spade_usage", "¿Cómo cargo los parámetros de mi propio motor en SPADE?", {}),
    # --- overview --------------------------------------------------------------------------------------------------
    ("overview", "¿Qué es SPADE?", {}),
    ("overview", "¿Qué puede simular esta plataforma?", {}),
    ("overview", "Dame un recorrido rápido de lo que puedes hacer.", {}),
    ("overview", "¿Qué plantas y controladores incluye SPADE?", {}),
    ("overview", "quien eres y para q sirve esta herramienta", {"typo": True}),
    # --- not_simulable / impossible --------------------------------------------------------------------------------
    ("not_simulable", "Simula un aerogenerador con generador de inducción doblemente alimentado.", {}),
    ("not_simulable", "¿Puedes correr un motor de reluctancia conmutada?", {}),
    ("not_simulable", "Modela el paquete de baterías de un auto eléctrico.", {}),
    ("not_simulable", "Simula un convertidor flyback con 3 salidas.", {}),
    ("not_simulable", "Quiero una simulación térmica de los devanados del motor.", {}),
    ("not_simulable", "Prueba una máquina asíncrona con mando escalar tensión-frecuencia.", {}),
    ("not_simulable", "Simula un motor paso a paso con micropasos.", {}),
    ("impossible", "Haz girar el motor DC de stock a 60000 rad/s.", {"plant": "dc_perm_ex_v2", "values": [v(W, 60000, "60000 rad/s")]}),
    ("impossible", "Haz que el reductor entregue 40 V con 12 V de entrada.", {"plant": "buck_v1"}),
    ("impossible", "Simula el PMSM durante menos tres segundos.", {"plant": "pmsm_v1"}),
    ("impossible", "Pon una carga de 700 N·m en el motor DC de stock.", {"plant": "dc_perm_ex_v2"}),
    ("impossible", "Simula el convertidor de red con carga de 0 ohm.", {"plant": "vsc_dpc_v1"}),
    # --- not_documented --------------------------------------------------------------------------------------------
    ("not_documented", "¿SPADE tiene modo hardware-in-the-loop con dSPACE?", {}),
    ("not_documented", "¿Cómo activo el módulo de inyección de fallas de SPADE?", {}),
    ("not_documented", "¿Dónde está el ajuste de coordinación multimotor de SPADE?", {}),
    ("not_documented", "¿SPADE genera código C para mi microcontrolador?", {}),
    ("not_documented", "¿Qué hace la opción 'solver turbo' de SPADE?", {}),
    ("not_documented", "¿Cómo entro al panel en la nube de SPADE?", {}),
    # --- conversation ----------------------------------------------------------------------------------------------
    ("conversation", "¡Hola!", {}),
    ("conversation", "Gracias, me sirvió mucho.", {}),
    ("conversation", "Buenas tardes.", {}),
    ("conversation", "¡Genial, gracias!", {"context": ["¿Qué es la fuerza contraelectromotriz?"]}),
    # --- clarify ---------------------------------------------------------------------------------------------------
    ("clarify", "Haz lo de antes.", {}),
    ("clarify", "Mmm, no sé.", {}),
    ("clarify", "¿Y el otro?", {}),
    ("clarify", "más rápido", {}),
]

EN += [
    ("configure", "Simulate the stock DC motor with MPC tracking 250 rad/s and a 3 N·m load for 800 ms.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 250, "250 rad/s"), v(T, 3, "3 N·m"), v(N, 0.8, "800 ms")]}),
    ("configure", "Run the buck at 2.5 V out, 5 V in, 4 ohm load, PI.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 2.5, "2.5 V"), v("buck_vin_v", 5, "5 V"), v("load_resistance_ohm", 4, "4 ohm")]}),
    ("configure", "PMG132 with MPC, 3000 rpm, 0.5 s.",
     {"plant": "dc_pmg132_v2", "controller": "MPC", "values": [v(W, round(3000 * RPM, 4), "3000 rpm"), v(N, 0.5, "0.5 s")]}),
    ("configure", "Grid-tied VSC with DPC, voltage limit 600 V, 1 s.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("vsc_voltage_limit_v", 600, "600 V"), v(N, 1, "1 s")]}),
    ("configure", "Simulate the stock DC motor under PI with 1 % mechanical noise.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v("mechanical_noise_pct", 1, "1 % mechanical noise")]}),
    ("configure", "Torque control of the stock DC motor with PI, 7 N·m reference.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(L, 7, "7 N·m reference")]}),
    ("configure", "Stock DC motor, PI, at its rated speed with 60 percent of rated torque as load.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 300, "at its rated speed", "relative"), v(T, 9.6, "60 percent of rated torque", "relative")]}),
    ("configure", "Stock DC motor with PI at 0.9 times rated speed.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 270, "0.9 times rated speed", "relative")]}),
    ("configure", "I want the stock DC motor with MPC carrying a full rated-torque load at 200 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 200, "200 rad/s"), v(T, 16, "a full rated-torque load", "relative")]}),
    ("configure", "Simulate a converter.", {"plant": None, "ask": ["plant"]}),
    ("configure", "Set up something with the PI controller at 5 V.", {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 5, "5 V")]}),
    ("configure", "Run the DC motor at 120 rad/s.", {"plant": None, "values": [v(W, 120, "120 rad/s")], "ask": ["which DC motor", "controller"]}),
    ("change_value", "And the load at 2 N·m.",
     {"context": ["Stock DC motor with PI.", "Speed 90 rad/s.", "Duration 1 s."], "values": [v(T, 2, "2 N·m")]}),
    ("change_value", "Put it back to the default duration.", {"context": ["Stock DC motor with PI, 3 s."], "values": []}),
    ("change_value", "Use the MTPA variant instead.", {"context": ["PMSM with naive FOC at 3 A."], "values": [], "controller": "FOC_MTPA"}),
    ("change_value", "Bump the input voltage to 20 V.", {"context": ["Buck with PI, 5 V out from 12 V."], "values": [v("buck_vin_v", 20, "20 V")]}),
    ("theory", "What is a bode plot used for?", {}),
    ("theory", "How does pulse-width modulation produce an average voltage?", {}),
    ("theory", "Why does a DC motor's speed drop under load?", {}),
    ("theory", "What is the torque constant of a motor?", {}),
    ("theory", "Explain phase margin.", {}),
    ("theory", "What is the difference between a synchronous and an induction machine?", {}),
    ("theory", "How does space vector modulation work?", {}),
    ("theory", "What is ripple in a power converter output?", {}),
    ("theory", "Why is a cascaded speed and current loop common in drives?", {}),
    ("theory", "What is the d axis and the q axis?", {}),
    ("spade_usage", "How do I set a load step in the SPADE page?", {}),
    ("spade_usage", "How do I read the assistant's draft panel?", {}),
    ("spade_usage", "Where do I find the documentation inside SPADE?", {}),
    ("spade_usage", "How do I reproduce a run with the same seed?", {}),
    ("spade_usage", "How do I switch the assistant to Spanish?", {}),
    ("spade_usage", "How do I cancel a job that is running?", {}),
    ("overview", "What is SPADE good for in a power electronics course?", {}),
    ("overview", "Summarize SPADE's capabilities in a few lines.", {}),
    ("not_simulable", "Simulate a solar MPPT boost converter.", {}),
    ("not_simulable", "Run a brushless DC motor with hall sensors and six-step commutation.", {}),
    ("not_simulable", "Simulate a full electric vehicle drive cycle.", {}),
    ("not_documented", "How do I connect SPADE to my PLC over Modbus?", {}),
    ("not_documented", "Is there a SPADE plugin for LabVIEW?", {}),
    ("not_documented", "Where do I upload my license key in SPADE?", {}),
    ("conversation", "Bye, see you later.", {}),
    ("conversation", "Cool.", {"context": ["PI on the factory DC drive, hundred rad/s please.", "Yes."]}),
    ("clarify", "Same as yesterday but different.", {}),
    ("clarify", "Can you do it?", {}),
    ("impossible", "Have the PMSM deliver a current reference of 10000 A.", {"plant": "pmsm_v1"}),
    ("propose", "Fine, I'm done configuring; propose it.", {"context": ["PMG132 with PI, 2 Nm torque reference.", "Make it 0.4 s."]}),
]

ES += [
    ("configure", "Simula el motor DC de stock con MPC siguiendo 230 rad/s y una carga de 2 N·m durante 700 ms.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 230, "230 rad/s"), v(T, 2, "2 N·m"), v(N, 0.7, "700 ms")]}),
    ("configure", "Corre el buck a 3 V de salida, 9 V de entrada, carga de 6 ohm, con PI.",
     {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 3, "3 V"), v("buck_vin_v", 9, "9 V"), v("load_resistance_ohm", 6, "6 ohm")]}),
    ("configure", "PMG132 con MPC, 2500 rpm, 0,5 s.",
     {"plant": "dc_pmg132_v2", "controller": "MPC", "values": [v(W, round(2500 * RPM, 4), "2500 rpm"), v(N, 0.5, "0,5 s")]}),
    ("configure", "VSC conectado a red con DPC, límite de tensión 650 V, 1 s.",
     {"plant": "vsc_dpc_v1", "controller": "DPC", "values": [v("vsc_voltage_limit_v", 650, "650 V"), v(N, 1, "1 s")]}),
    ("configure", "Simula el motor DC de stock con PI y 2 % de ruido mecánico.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v("mechanical_noise_pct", 2, "2 % de ruido mecánico")]}),
    ("configure", "Control de par del motor DC de stock con PI, referencia de 5 N·m.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(L, 5, "referencia de 5 N·m")]}),
    ("configure", "Motor DC de stock con PI, a su velocidad nominal y con el 40 por ciento del par nominal como carga.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 300, "a su velocidad nominal", "relative"), v(T, 6.4, "40 por ciento del par nominal", "relative")]}),
    ("configure", "Motor DC de stock con PI a 0,8 veces la velocidad nominal.",
     {"plant": "dc_perm_ex_v2", "controller": "PI", "values": [v(W, 240, "0,8 veces la velocidad nominal", "relative")]}),
    ("configure", "Quiero el motor DC de stock con MPC con el par nominal completo de carga a 210 rad/s.",
     {"plant": "dc_perm_ex_v2", "controller": "MPC", "values": [v(W, 210, "210 rad/s"), v(T, 16, "el par nominal completo de carga", "relative")]}),
    ("configure", "Simula un convertidor.", {"plant": None, "ask": ["planta"]}),
    ("configure", "Arma algo con el controlador PI a 5 V.", {"plant": "buck_v1", "controller": "PI", "values": [v("buck_vout_ref_v", 5, "5 V")]}),
    ("configure", "Corre el motor DC a 130 rad/s.", {"plant": None, "values": [v(W, 130, "130 rad/s")], "ask": ["qué motor DC", "controlador"]}),
    ("change_value", "Y la carga en 3 N·m.",
     {"context": ["Motor DC de stock con PI.", "Velocidad 90 rad/s.", "Duración 1 s."], "values": [v(T, 3, "3 N·m")]}),
    ("change_value", "Vuelve a la duración por defecto.", {"context": ["Motor DC de stock con PI, 3 s."], "values": []}),
    ("change_value", "Usa la variante MTPA mejor.", {"context": ["PMSM con FOC simple a 3 A."], "values": [], "controller": "FOC_MTPA"}),
    ("change_value", "Sube la tensión de entrada a 18 V.", {"context": ["Buck con PI, 5 V de salida desde 12 V."], "values": [v("buck_vin_v", 18, "18 V")]}),
    ("theory", "¿Para qué sirve un diagrama de Bode?", {}),
    ("theory", "¿Cómo produce la modulación por ancho de pulso una tensión media?", {}),
    ("theory", "¿Por qué baja la velocidad de un motor DC con carga?", {}),
    ("theory", "¿Qué es la constante de par de un motor?", {}),
    ("theory", "Explica el margen de fase.", {}),
    ("theory", "¿Qué diferencia hay entre una máquina síncrona y una de inducción?", {}),
    ("theory", "¿Cómo funciona la modulación vectorial espacial?", {}),
    ("theory", "¿Qué es el rizado en la salida de un convertidor?", {}),
    ("theory", "¿Por qué es común un lazo de velocidad en cascada con uno de corriente?", {}),
    ("theory", "¿Qué son el eje d y el eje q?", {}),
    ("spade_usage", "¿Cómo pongo un escalón de carga en la página de SPADE?", {}),
    ("spade_usage", "¿Cómo leo el panel del borrador del asistente?", {}),
    ("spade_usage", "¿Dónde encuentro la documentación dentro de SPADE?", {}),
    ("spade_usage", "¿Cómo repito una corrida con la misma semilla?", {}),
    ("spade_usage", "¿Cómo cambio el asistente a inglés?", {}),
    ("spade_usage", "¿Cómo cancelo un trabajo que está corriendo?", {}),
    ("overview", "¿Para qué sirve SPADE en un curso de electrónica de potencia?", {}),
    ("overview", "Resume en pocas líneas lo que hace SPADE.", {}),
    ("not_simulable", "Simula un convertidor elevador con MPPT solar.", {}),
    ("not_simulable", "Corre un motor brushless con sensores hall y conmutación de seis pasos.", {}),
    ("not_simulable", "Simula un ciclo de manejo completo de un vehículo eléctrico.", {}),
    ("not_documented", "¿Cómo conecto SPADE a mi PLC por Modbus?", {}),
    ("not_documented", "¿Hay un complemento de SPADE para LabVIEW?", {}),
    ("not_documented", "¿Dónde subo mi clave de licencia en SPADE?", {}),
    ("conversation", "Chao, nos vemos.", {}),
    ("conversation", "Bacán.", {"context": ["Motor DC de stock con PI a 100 rad/s.", "Sí."]}),
    ("clarify", "Igual que ayer pero distinto.", {}),
    ("clarify", "¿Puedes hacerlo?", {}),
    ("impossible", "Que el PMSM tenga una referencia de corriente de 9000 A.", {"plant": "pmsm_v1"}),
    ("propose", "Listo, terminé de configurar; propónlo.", {"context": ["PMG132 con PI, referencia de par de 2 Nm.", "Que dure 0,4 s."]}),
]


def items() -> list:
    out = []
    for lang, rows in (("en", EN), ("es", ES)):
        for k, (intent, text, extra) in enumerate(rows, 1):
            out.append({"id": f"p{lang}{k:03d}", "lang": lang, "intent": intent, "text": text, **extra})
    return out


def split(rows: list) -> list:
    rng = random.Random(SEED)
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["intent"], r["lang"]), []).append(r)
    for key in sorted(groups):
        g = sorted(groups[key], key=lambda r: r["id"])
        rng.shuffle(g)
        n_test = round(len(g) * 0.4)
        for i, r in enumerate(g):
            r["part"] = "test" if i < n_test else "dev"
    return rows


def check(rows: list) -> list:
    sys.path.insert(0, str(ROOT / "experiments"))
    import holdout

    flt = holdout.NearDuplicateFilter([h for h in holdout.load_holdout() if h[0] != "pipeline_b1"])  # not against itself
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


#: Label corrections made on 2026-12-14 after reading README.md "What's inside", BEFORE any measurement and without
#: changing the dev/test split (it is computed from the original labels, then these are applied): SPADE does inject
#: faults (DC Motor and AI Diagnostics pages) and does export C (Edge Deployment, C2000 kits), so these are usage questions.
LABEL_FIXES = {"pen093": "spade_usage", "pes093": "spade_usage", "pen095": "spade_usage", "pes095": "spade_usage"}


def main() -> int:
    import yaml

    rows = split(items())
    for r in rows:
        if r["id"] in LABEL_FIXES:
            r["label_fix"] = f"{r['intent']} -> {LABEL_FIXES[r['id']]} (README.md, before any measurement)"
            r["intent"] = LABEL_FIXES[r["id"]]
    bad = check(rows)
    if bad:
        for b in bad:
            print("NEAR", *b)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    head = ("# B1 (PLAN_V040): labeled requests of the pipeline engine. Generated by experiments/pipeline_labeled_src.py;\n"
            "# committed before any router or extractor code. part: dev (iterate) / test (reserved: bank pipeline_b1 of\n"
            "# eval_holdout_ids.txt; not read while developing). Everything SPADE produces is simulated.\n")
    OUT.write_text(head + yaml.safe_dump({"seed": SEED, "items": rows}, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    import collections

    c = collections.Counter((r["lang"], r["part"]) for r in rows)
    print(len(rows), dict(c), collections.Counter(r["intent"] for r in rows))
    if "--reserve" in sys.argv:
        sys.path.insert(0, str(ROOT / "experiments"))
        import holdout

        lines = [f"pipeline_b1\t{r['id']}\t{t}" for r in rows if r["part"] == "test" for t in [r["text"], *r.get("context", [])]]
        with holdout.HOLDOUT.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("reserved", len(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
