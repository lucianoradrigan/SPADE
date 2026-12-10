"""Source of the v3 sampling requests (platform_retrain_v3; Luciano 2026-12-08/09). Written new on 2026-12-09, before any
sampling; none was copied from an evaluation set. `python experiments/sampling_requests_v3_src.py` writes
docs/audit/assistant/f1_17_retrain_v3/sampling_requests_candidates.json; experiments/build_platform_sft_v3.py filter
then drops every candidate that is a near-duplicate of a reserved case (holdout.py) and writes sampling_requests.json.

Kinds and their automatic checks are in build_platform_sft_v3.check(). `missing`: words (any language) of which the
question back must name at least one. `not_simulable`: the theory answer must end with the v6 line.
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/audit/assistant/f1_17_retrain_v3/sampling_requests_candidates.json"

CONFIG = {
    "en": [
        "Run the DC motor with a PI controller at 95 rad/s for 0.25 s.",
        "Simulate the permanent-magnet DC motor, PI, reference 140 rad/s, load 0.6 N·m.",
        "DC motor with MPC please, speed target 70 rad/s, simulate 0.45 s.",
        "I need the PMG 132 machine at 1800 rpm with PI for half a second.",
        "Set up the buck converter with 36 V input and a 5 V output reference.",
        "Buck converter, Vin 18 V, output 3.3 V, run it for 20 ms.",
        "Simulate the VSC with DPC at 40 V and 50 Hz.",
        "PMSM current control with MTPA, q-axis current step of 6 A.",
        "Run the DC motor at 900 rpm with PI and a load of 0.3 N·m.",
        "Please simulate the DC motor at 60 rad/s using MPC with 0.2 N·m of load for 0.35 s.",
        "Configure the PMG 132 at 110 rad/s with PI and 40 % of rated load.",
        "Simulate the buck from 24 V down to 9 V for 15 ms.",
        "DC motor, PI, 175 rad/s, 0.8 s simulation.",
        "Run the DC drive with PI at 2400 rpm.",
        "VSC under DPC, 45 V reference amplitude, 60 Hz, 0.2 s.",
        "Simulate the DC motor at 50 rad/s with PI, load torque 0.1 N·m, 600 ms.",
        "Run the PMG 132 motor with MPC at 90 rad/s for 0.4 s.",
        "Buck converter at 48 V input, regulate 12 V, simulate 30 ms.",
        "Simulate the PMSM with the i_d = 0 policy and a 4 A torque-current step.",
        "DC motor with PI, speed reference 130 rad/s, supply 48 V.",
        "Please run the DC motor at 1500 rpm under MPC for 300 ms.",
        "PMG 132 with PI at 160 rad/s and 25 % of the nominal torque as load.",
        "Simulate the buck converter, input 30 V, output 6 V.",
    ],
    "es": [
        "Simula el motor DC con un PI a 85 rad/s durante 0,25 s.",
        "Corre el motor DC de imanes permanentes con PI, referencia 145 rad/s y carga de 0,5 N·m.",
        "Motor DC con MPC, velocidad objetivo 75 rad/s, simula 0,45 s.",
        "Necesito la máquina PMG 132 a 1600 rpm con PI durante medio segundo.",
        "Configura el convertidor buck con 36 V de entrada y 5 V de salida.",
        "Convertidor buck, entrada 20 V, salida 3,3 V, simula 20 ms.",
        "Simula el VSC con DPC a 42 V y 50 Hz.",
        "Control de corriente del PMSM con MTPA, escalón de corriente q de 5 A.",
        "Corre el motor DC a 1000 rpm con PI y una carga de 0,35 N·m.",
        "Simula el motor DC a 65 rad/s con MPC, 0,25 N·m de carga, durante 0,35 s.",
        "Configura el PMG 132 a 105 rad/s con PI y 35 % de la carga nominal.",
        "Simula el buck de 24 V a 10 V durante 15 ms.",
        "Motor DC, PI, 170 rad/s, simulación de 0,7 s.",
        "Corre el accionamiento DC con PI a 2200 rpm.",
        "VSC con DPC, amplitud de referencia 44 V, 60 Hz, 0,2 s.",
        "Simula el motor DC a 55 rad/s con PI, par de carga 0,15 N·m, 500 ms.",
        "Corre el motor PMG 132 con MPC a 95 rad/s durante 0,4 s.",
        "Convertidor buck con 48 V de entrada, regula 15 V, simula 30 ms.",
        "Simula el PMSM con la política i_d = 0 y un escalón de 3 A de corriente de par.",
        "Motor DC con PI, referencia de velocidad 125 rad/s, alimentación 48 V.",
        "Corre el motor DC a 1400 rpm con MPC durante 300 ms.",
        "PMG 132 con PI a 155 rad/s y 20 % del par nominal como carga.",
        "Simula el convertidor buck, entrada 28 V, salida 7 V.",
    ],
}

DEFAULTS = {
    "en": [
        "Just run the DC motor, whatever settings are standard.",
        "Give me a quick buck converter simulation.",
        "Simulate the PMSM current control demo.",
        "Start a VSC simulation with the usual settings.",
        "Run the PMG 132 drive with MPC.",
        "Show me the DC motor under MPC.",
        "Can I get a default PMG 132 run?",
        "Simulate the DC motor at its standard speed for 400 ms.",
    ],
    "es": [
        "Corre el motor DC con la configuración estándar.",
        "Dame una simulación rápida del convertidor buck.",
        "Simula la demo de control de corriente del PMSM.",
        "Haz una simulación del VSC con los valores habituales.",
        "Corre el accionamiento PMG 132 con MPC.",
        "Muéstrame el motor DC con MPC.",
        "¿Me haces una corrida por defecto del PMG 132?",
        "Simula el motor DC a su velocidad estándar durante 400 ms.",
    ],
}

OBJECTIVE = {
    "en": [
        "Tune the DC motor PI so that the settling time is below 80 ms.",
        "Find PI gains for the PMG 132 with less than 4 % overshoot.",
        "I want the DC motor speed error under 0.5 % in steady state; tune the PI.",
        "Adjust the buck PI so the output overshoot stays under 2 %.",
        "Tune the DC motor controller for a rise time of about 30 ms.",
    ],
    "es": [
        "Ajusta el PI del motor DC para que el tiempo de establecimiento sea menor a 80 ms.",
        "Busca ganancias del PI del PMG 132 con menos de 4 % de sobreimpulso.",
        "Quiero un error de velocidad del motor DC bajo 0,5 % en régimen; ajusta el PI.",
        "Ajusta el PI del buck para que el sobreimpulso de salida no pase de 2 %.",
        "Sintoniza el controlador del motor DC para un tiempo de subida de unos 30 ms.",
    ],
}

IMPOSSIBLE = {
    "en": [
        "Simulate a squirrel-cage induction motor at 1450 rpm.",
        "Run a flyback converter from 12 V to 5 V.",
        "Simulate a stepper motor with microstepping.",
        "Inject a winding short circuit into the PMSM and simulate it.",
        "Simulate a Ćuk converter.",
    ],
    "es": [
        "Simula un motor de inducción jaula de ardilla a 1450 rpm.",
        "Corre un convertidor flyback de 12 V a 5 V.",
        "Simula un motor paso a paso con micropasos.",
        "Inyecta un cortocircuito de devanado en el PMSM y simúlalo.",
        "Simula un convertidor elevador boost de 12 V a 24 V.",
    ],
}

ASK = {
    "en": [
        ("Simulate the motor I bought last month.", ["parameter", "data", "resistance", "inductance", "rated", "datasheet", "which motor"]),
        ("Run my company's DC motor with PI.", ["parameter", "data", "resistance", "inductance", "rated", "datasheet"]),
        ("Use our own servo motor and simulate a speed step.", ["parameter", "data", "resistance", "inductance", "rated", "datasheet", "which"]),
        ("I have a converter at the lab; simulate it.", ["converter", "parameter", "data", "which", "topology", "voltage"]),
        ("Make the DC motor respond faster.", ["how fast", "target", "settling", "rise", "overshoot", "time", "number", "value"]),
        ("Improve the buck converter's regulation.", ["target", "overshoot", "ripple", "error", "settling", "value", "how much"]),
        ("Tune the PMG 132 so it behaves better.", ["target", "overshoot", "settling", "error", "rise", "what"]),
        ("Run the DC motor at 12000 rad/s.", ["range", "maximum", "max", "limit", "rated", "exceed", "above"]),
        ("Simulate the buck with 400 V at the input.", ["range", "maximum", "max", "limit", "exceed", "above"]),
        ("Simulate the VSC at 230 V.", ["peak", "rms", "phase", "line"]),
        ("Run the grid inverter with a 120 V reference.", ["peak", "rms", "phase", "line"]),
        ("Simulate a motor with 3 kW.", ["which", "motor", "plant", "type", "dc", "pmsm"]),
        ("Run my PMSM at its rated point.", ["parameter", "data", "rated", "resistance", "inductance", "flux", "datasheet"]),
        ("Simulate the DC motor at the speed my client needs.", ["speed", "value", "reference", "how much", "what"]),
        ("Set the load torque to what my pump needs and run it.", ["torque", "value", "load", "how much", "n·m", "what"]),
        ("Simulate our inverter with the filter we designed.", ["filter", "inductance", "capacitance", "parameter", "value", "data"]),
        ("Make the PMSM current loop as good as possible.", ["target", "criterion", "overshoot", "settling", "what", "metric"]),
        ("Run the DC motor at -300 rad/s.", ["negative", "range", "quadrant", "limit", "direction", "minimum"]),
        ("Simulate the buck so the output is higher than the input.", ["step-down", "higher", "boost", "output", "input", "range", "cannot"]),
        ("Use the motor from my thesis.", ["parameter", "data", "resistance", "inductance", "rated", "which"]),
        ("Simulate a converter at 10 kW.", ["which", "converter", "topology", "plant", "buck", "vsc"]),
        ("Run the DC motor with the gains my professor gave me.", ["gain", "kp", "ki", "value", "which"]),
        ("Simulate the VSC at 300 V line voltage peak or whatever.", ["peak", "rms", "phase", "line"]),
        ("Run the PMG 132 at 900 rad/s.", ["range", "maximum", "max", "limit", "rated", "exceed", "above"]),
        ("Simulate my drive.", ["which", "motor", "drive", "plant", "parameter", "data"]),
        ("Simulate the DC motor with the inertia of my flywheel.", ["inertia", "value", "kg", "how much", "what"]),
    ],
    "es": [
        ("Simula el motor que compré el mes pasado.", ["parámetro", "dato", "resistencia", "inductancia", "nominal", "hoja de datos", "cuál"]),
        ("Corre el motor DC de mi empresa con PI.", ["parámetro", "dato", "resistencia", "inductancia", "nominal", "hoja de datos"]),
        ("Usa nuestro propio servomotor y simula un escalón de velocidad.", ["parámetro", "dato", "resistencia", "inductancia", "nominal", "cuál"]),
        ("Tengo un convertidor en el laboratorio; simúlalo.", ["convertidor", "parámetro", "dato", "cuál", "topología", "tensión"]),
        ("Haz que el motor DC responda más rápido.", ["qué tan", "objetivo", "establecimiento", "subida", "sobreimpulso", "tiempo", "valor"]),
        ("Mejora la regulación del convertidor buck.", ["objetivo", "sobreimpulso", "rizado", "error", "establecimiento", "valor", "cuánto"]),
        ("Sintoniza el PMG 132 para que funcione mejor.", ["objetivo", "sobreimpulso", "establecimiento", "error", "subida", "qué"]),
        ("Corre el motor DC a 12000 rad/s.", ["rango", "máximo", "límite", "nominal", "supera", "excede"]),
        ("Simula el buck con 400 V en la entrada.", ["rango", "máximo", "límite", "supera", "excede"]),
        ("Simula el VSC a 230 V.", ["pico", "eficaz", "rms", "fase", "línea"]),
        ("Corre el inversor de red con una referencia de 120 V.", ["pico", "eficaz", "rms", "fase", "línea"]),
        ("Simula un motor de 3 kW.", ["cuál", "motor", "planta", "tipo", "dc", "pmsm"]),
        ("Corre mi PMSM en su punto nominal.", ["parámetro", "dato", "nominal", "resistencia", "inductancia", "flujo", "hoja de datos"]),
        ("Simula el motor DC a la velocidad que necesita mi cliente.", ["velocidad", "valor", "referencia", "cuánto", "qué"]),
        ("Pon el par de carga que necesita mi bomba y córrelo.", ["par", "valor", "carga", "cuánto", "n·m", "qué"]),
        ("Simula nuestro inversor con el filtro que diseñamos.", ["filtro", "inductancia", "capacitancia", "parámetro", "valor", "dato"]),
        ("Deja el lazo de corriente del PMSM lo mejor posible.", ["objetivo", "criterio", "sobreimpulso", "establecimiento", "qué", "métrica"]),
        ("Corre el motor DC a -300 rad/s.", ["negativ", "rango", "cuadrante", "límite", "sentido", "mínimo"]),
        ("Simula el buck para que la salida sea mayor que la entrada.", ["reductor", "mayor", "boost", "salida", "entrada", "rango", "no puede"]),
        ("Usa el motor de mi tesis.", ["parámetro", "dato", "resistencia", "inductancia", "nominal", "cuál"]),
        ("Simula un convertidor de 10 kW.", ["cuál", "convertidor", "topología", "planta", "buck", "vsc"]),
        ("Corre el motor DC con las ganancias que me dio mi profesor.", ["ganancia", "kp", "ki", "valor", "cuál"]),
        ("Simula el VSC a 300 V de línea, pico o lo que sea.", ["pico", "eficaz", "rms", "fase", "línea"]),
        ("Corre el PMG 132 a 900 rad/s.", ["rango", "máximo", "límite", "nominal", "supera", "excede"]),
        ("Simula mi accionamiento.", ["cuál", "motor", "accionamiento", "planta", "parámetro", "dato"]),
        ("Simula el motor DC con la inercia de mi volante.", ["inercia", "valor", "kg", "cuánto", "qué"]),
    ],
}

NODOC = {
    "en": [
        "How do I import a Simulink model into SPADE?",
        "Where is SPADE's ANSYS Maxwell co-simulation page?",
        "Does SPADE have a CAN bus monitor?",
        "How do I connect SPADE to LabVIEW?",
        "Which battery models does SPADE include?",
        "Where do I set up multi-user logins in SPADE?",
        "What does SPADE's thermal derating page show?",
        "How do I export a SPADE run to a dSPACE board?",
        "Does SPADE simulate wind turbine generators?",
        "Where is the efficiency map of the PMG 132 in SPADE?",
        "What is SPADE's Hardware-in-the-Loop page?",
        "How do I sync SPADE projects to the cloud?",
        "Which SPADE page shows the motor's temperature over time?",
        "What result did SPADE get for the 5 kW traction motor benchmark?",
        "Where do I find the SPADE EMI analysis tool?",
        "Does SPADE have a Modbus interface?",
    ],
    "es": [
        "¿Cómo importo un modelo de Simulink en SPADE?",
        "¿Dónde está la página de co-simulación con ANSYS Maxwell de SPADE?",
        "¿SPADE tiene un monitor de bus CAN?",
        "¿Cómo conecto SPADE con LabVIEW?",
        "¿Qué modelos de batería trae SPADE?",
        "¿Dónde configuro inicios de sesión multiusuario en SPADE?",
        "¿Qué muestra la página de reducción térmica de SPADE?",
        "¿Cómo exporto una corrida de SPADE a una placa dSPACE?",
        "¿SPADE simula generadores de turbinas eólicas?",
        "¿Dónde está el mapa de eficiencia del PMG 132 en SPADE?",
        "¿Qué es la página Hardware-in-the-Loop de SPADE?",
        "¿Cómo sincronizo proyectos de SPADE con la nube?",
        "¿Qué página de SPADE muestra la temperatura del motor en el tiempo?",
        "¿Qué resultado obtuvo SPADE en el benchmark del motor de tracción de 5 kW?",
        "¿Dónde encuentro la herramienta de análisis EMI de SPADE?",
        "¿SPADE tiene interfaz Modbus?",
    ],
}

THEORY = {
    "en": [
        "Why does a PI speed loop overshoot when the integral gain is too high?",
        "What is the difference between peak and RMS phase voltage?",
        "How does space vector modulation work?",
        "Why do buck converters need an output capacitor?",
        "What is back-EMF in a DC machine?",
        "Explain the d-q transformation in simple terms.",
        "What does model predictive control optimise at each step?",
        "Why is anti-windup needed in a PI controller?",
        "What limits the bandwidth of a current loop?",
        "How does a bearing outer-race defect show up in vibration spectra?",
        "What is the role of the LC filter in a grid-connected inverter?",
        "Why does a salient PMSM produce reluctance torque?",
        "What is continuous versus discontinuous conduction mode in a buck?",
        "How does field weakening extend the speed range of a PMSM?",
        "What does the phase margin tell me about a control loop?",
        "Why is dead time inserted between complementary switches?",
        "How does the armature inductance affect current ripple?",
        "What is the electrical time constant of a DC motor?",
    ],
    "es": [
        "¿Por qué un lazo PI de velocidad tiene sobreimpulso cuando la ganancia integral es muy alta?",
        "¿Cuál es la diferencia entre tensión de fase pico y eficaz?",
        "¿Cómo funciona la modulación por vector espacial?",
        "¿Por qué los convertidores buck necesitan un condensador de salida?",
        "¿Qué es la fuerza contraelectromotriz en una máquina DC?",
        "Explica la transformación d-q en palabras simples.",
        "¿Qué optimiza el control predictivo por modelo en cada paso?",
        "¿Por qué se necesita anti-windup en un controlador PI?",
        "¿Qué limita el ancho de banda de un lazo de corriente?",
        "¿Cómo aparece un defecto en la pista externa de un rodamiento en el espectro de vibración?",
        "¿Qué papel cumple el filtro LC en un inversor conectado a la red?",
        "¿Por qué un PMSM con saliencia produce par de reluctancia?",
        "¿Qué es el modo de conducción continua y discontinua en un buck?",
        "¿Cómo extiende el debilitamiento de campo el rango de velocidad de un PMSM?",
        "¿Qué me dice el margen de fase sobre un lazo de control?",
        "¿Por qué se inserta tiempo muerto entre interruptores complementarios?",
        "¿Cómo afecta la inductancia de armadura al rizado de corriente?",
        "¿Qué es la constante de tiempo eléctrica de un motor DC?",
    ],
}

THEORY_NOT_SIMULABLE = {
    "en": [
        "How does V/f control of an induction motor work?",
        "Why does an induction motor need slip to produce torque?",
        "How does a flyback converter store energy?",
        "Explain how a boost converter steps up the voltage.",
        "How does a switched reluctance motor produce torque?",
    ],
    "es": [
        "¿Cómo funciona el control V/f de un motor de inducción?",
        "¿Por qué un motor de inducción necesita deslizamiento para producir par?",
        "¿Cómo almacena energía un convertidor flyback?",
        "Explica cómo un convertidor boost eleva la tensión.",
        "¿Cómo produce par un motor de reluctancia conmutada?",
    ],
}

SPADE = {
    "en": [
        "How do I follow a job I launched from the chat?",
        "Where can I compare two runs?",
        "Which page shows the trained classifiers and their versions?",
        "How do I export the configuration of a run?",
        "Where do I bring in a PLECS model?",
    ],
    "es": [
        "¿Cómo sigo un trabajo que lancé desde el chat?",
        "¿Dónde comparo dos corridas?",
        "¿Qué página muestra los clasificadores entrenados y sus versiones?",
        "¿Cómo exporto la configuración de una corrida?",
        "¿Dónde traigo un modelo de PLECS?",
    ],
}


def main() -> None:
    reqs = []

    def add(kind, lang, text, **extra):
        reqs.append({"id": f"v3r{len(reqs) + 1:03d}", "kind": kind, "lang": lang, "turns": [text], **extra})

    for lang in ("en", "es"):
        for t in CONFIG[lang]:
            add("config", lang, t)
        for t in DEFAULTS[lang]:
            add("defaults", lang, t)
        for t in OBJECTIVE[lang]:
            add("objective", lang, t)
        for t in IMPOSSIBLE[lang]:
            add("impossible", lang, t)
        for t, miss in ASK[lang]:
            add("ask", lang, t, missing=miss)
        for t in NODOC[lang]:
            add("nodoc", lang, t)
        for t in THEORY[lang]:
            add("theory", lang, t)
        for t in THEORY_NOT_SIMULABLE[lang]:
            add("theory", lang, t, not_simulable=True)
        for t in SPADE[lang]:
            add("spade", lang, t)
    OUT.write_text(json.dumps({"note": __doc__.strip(), "requests": reqs}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    from collections import Counter

    print(len(reqs), Counter((r["kind"], r["lang"]) for r in reqs))


if __name__ == "__main__":
    main()
