"""The features of the coverage matrix (hotfix v0.4.1, H5), written 2026-12-18 BEFORE any measurement.

Every entry of SPADE's map of kind page, plant, controller and job (docs/assistant/SPADE_MAP.json, generated from the
code; ``build_matrix.py`` checks that none is missing), plus the features the H5 instructions name that the map lacks
as an entry of its own (PLECS, OpenModelica through FMU, fault diagnosis, export to ESP32 / RPi5 / C2000, the
assistant's cloud mode, MCP, ``spade doctor``) and a few others found in the code (Gymnasium environments, the ``spade
gui`` command). Their ids start with ``feature:``; H6 adds them to the map.

Per feature:
- ``accept``: the map entries an answer about it may route to (the feature, and the page that hosts it);
- ``name``: how a new user names it (es, en);
- ``typo``: the same name as typed fast (es, en);
- ``vague``: what it does, without its name (es, en);
- ``can``: a "can I …?" completion (es, en);
- ``vs``: the feature it is compared with.

The phrasings are natural new-user questions, written for this matrix; none comes from an evaluation set.
"""

F = {}


def f(fid, accept, name, typo, vague, can, vs):
    F[fid] = {"accept": [fid, *accept], "name": name, "typo": typo, "vague": vague, "can": can, "vs": vs}


# ---------------------------------------------------------------------------------------------------------- pages
f("overview", [], ("la página de resumen", "the overview page"), ("la pagina de resumne", "the overveiw page"),
  ("la pantalla de inicio que muestra el estado del espacio de trabajo", "the start screen that shows how my workspace is doing"),
  ("ver de un vistazo cuántas corridas tengo", "see at a glance how many runs I have"), "documentation")
f("experiment_runs", [], ("Experiment Runs", "Experiment Runs"), ("experimnet runs", "experiement runs"),
  ("el lugar donde quedan guardadas mis simulaciones anteriores y la cola de trabajos", "the place where my past simulations and the job queue are kept"),
  ("comparar dos corridas que ya hice", "compare two runs I already did"), "model_registry")
f("dc_motor", [], ("la página del motor DC", "the DC Motor page"), ("la pagina del motro DC", "the DC moter page"),
  ("la página donde simulo el motor de corriente continua con su controlador de velocidad", "the page where I simulate the direct current motor with its speed loop"),
  ("inyectar una falla de rodamiento en el motor DC", "inject a bearing fault into the DC motor"), "pmsm")
f("pmsm", [], ("la página PMSM / FOC", "the PMSM / FOC page"), ("la pagina PMSN FOC", "the PMSM FCO page"),
  ("la página del motor síncrono de imanes con control vectorial", "the page for the permanent magnet machine with vector control"),
  ("probar MTPA contra i_d = 0 en el PMSM", "try MTPA against i_d = 0 on the PMSM"), "dc_motor")
f("vsc_dpc", [], ("la página VSC / DPC", "the VSC / DPC page"), ("la pagina VCS DPC", "the VSC DCP page"),
  ("la página del inversor conectado a la red con filtro LC", "the page with the grid-tied inverter and its LC filter"),
  ("ver la respuesta del convertidor de red ante un escalón de potencia", "see how the grid converter answers a power step"), "dcdc_converters")
f("dcdc_converters", [], ("la página de convertidores DC-DC", "the DC-DC Converters page"), ("la pagina de convertidores DCDC buk", "the DC DC convertors page"),
  ("la página donde regulo la tensión de salida de un reductor", "the page where I regulate the output voltage of a step-down stage"),
  ("simular el buck con otra carga resistiva", "simulate the buck with a different resistive load"), "vsc_dpc")
f("plecs_plant_studio", [], ("PLECS Plant Studio", "PLECS Plant Studio"), ("PLCS plan estudio", "plecs plantstudio"),
  ("la parte donde creo plantas nuevas a partir de circuitos de otro programa", "the part where I build new plants from circuits made in another tool"),
  ("traer un modelo mío hecho en otro simulador", "bring in a model of mine made in another simulator"), "tuning_studio")
f("tuning_studio", [], ("Tuning Studio", "Tuning Studio"), ("tunning studio", "tunin studio"),
  ("la herramienta que busca automáticamente mejores ganancias para el controlador", "the tool that searches better controller gains for me"),
  ("optimizar las ganancias del PI con PSO", "optimise the PI gains with PSO"), "plecs_plant_studio")
f("rl_lab", [], ("RL Lab", "RL Lab"), ("RL lav", "R L lab"),
  ("donde se entrena un agente que aprende a controlar la planta por prueba y error", "where an agent learns to control the plant by trial and error"),
  ("entrenar un agente DQN sobre el motor DC", "train a DQN agent on the DC motor"), "tuning_studio")
f("ai_diagnostics", [], ("AI Diagnostics", "AI Diagnostics"), ("AI diagnostcs", "AI diagnositcs"),
  ("la página que me dice si un rodamiento está dañado a partir de las señales", "the page that tells me whether a bearing is damaged from the signals"),
  ("probar el clasificador con un archivo mío", "test the classifier with a file of mine"), "transfer_learning")
f("edge_deployment", [], ("Edge Deployment", "Edge Deployment"), ("edge deploiment", "edge deplyment"),
  ("la página para llevar el modelo entrenado a una placa pequeña", "the page to take the trained model onto a small board"),
  ("descargar el modelo para un microcontrolador", "download the model for a microcontroller"), "model_registry")
f("transfer_learning", [], ("Transfer Learning", "Transfer Learning"), ("tranfer learning", "transfer lerning"),
  ("adaptar un clasificador ya entrenado a otro motor con pocos datos", "adapt an already trained classifier to another motor with little data"),
  ("reentrenar el clasificador para otra máquina", "retrain the classifier for another machine"), "ai_diagnostics")
f("assistant", [], ("el asistente", "the assistant"), ("el asistnte", "the asistant"),
  ("el chat donde le pido simulaciones en lenguaje natural", "the chat where I ask for simulations in plain words"),
  ("pedirle una simulación escribiendo en español", "ask for a simulation by typing it in English"), "documentation")
f("model_registry", [], ("Model Registry", "Model Registry"), ("modle registery", "model regsitry"),
  ("la lista de clasificadores entrenados y cuál está promovido", "the list of trained classifiers and which one is promoted"),
  ("volver a una versión anterior del modelo", "roll back to an earlier model version"), "experiment_runs")
f("monitoring", [], ("la página de Monitoring", "the Monitoring page"), ("la pagina de monitorng", "the monitorin page"),
  ("la vista que vigila la máquina y avisa si algo se sale de lo normal", "the view that watches the machine and warns when something looks off"),
  ("ver las alarmas mientras corre una simulación", "watch alarms while a simulation runs"), "alert_history")
f("alert_history", [], ("Alert History", "Alert History"), ("alert histroy", "alert hsitory"),
  ("el registro de avisos que saltaron antes", "the log of warnings that fired earlier"),
  ("filtrar las alertas por severidad", "filter the alerts by severity"), "monitoring")
f("documentation", [], ("la página de Documentation", "the Documentation page"), ("la documentacion de spade", "the documentaion page"),
  ("donde leo las guías y los informes de validación", "where I read the guides and the validation reports"),
  ("buscar un informe de validación", "look up a validation report"), "algorithm_guide")
f("algorithm_guide", [], ("Algorithm Guide", "Algorithm Guide"), ("algoritm guide", "algorithim guide"),
  ("la guía que me ayuda a elegir qué método usar", "the guide that helps me pick which method to use"),
  ("saber si me conviene PSO o Bayesian", "find out whether PSO or Bayesian suits me"), "documentation")
# --------------------------------------------------------------------------------------------------------- plants
f("plant_dc_perm_ex_v1", ["dc_motor"], ("la planta dc_perm_ex_v1", "the dc_perm_ex_v1 plant"), ("la planta dc_perm_ex v1 congelda", "the dc perm ex v1 plnt"),
  ("la versión vieja y congelada del motor DC que copia a GEM tal cual", "the old frozen DC motor version that copies GEM as it is"),
  ("usar todavía la versión v1 congelada del motor DC", "still use the frozen v1 DC motor"), "plant_dc_perm_ex_v2")
f("plant_dc_perm_ex_v2", ["dc_motor"], ("el motor DC de stock (dc_perm_ex_v2)", "the stock DC motor (dc_perm_ex_v2)"), ("el motor dc de stok", "the stock dc motr"),
  ("el motor de corriente continua que viene por defecto", "the direct current motor that comes by default"),
  ("simular el motor DC de stock con carga", "simulate the stock DC motor with a load"), "plant_dc_pmg132_v2")
f("plant_dc_pmg132_v1", ["dc_motor"], ("la planta dc_pmg132_v1", "the dc_pmg132_v1 plant"), ("la planta pmg132 v1 congeldaa", "the pmg 132 v1 plnt"),
  ("la versión congelada del motor con los datos de hoja del PMG 132", "the frozen version of the motor with the PMG 132 datasheet values"),
  ("comparar la v1 congelada del PMG 132 con la v2", "compare the frozen PMG 132 v1 with v2"), "plant_dc_pmg132_v2")
f("plant_dc_pmg132_v2", ["dc_motor"], ("el motor PMG 132", "the PMG 132 motor"), ("el motor PMG132 de hoja de datso", "the PMG132 datsheet motor"),
  ("el motor DC armado con los valores de la hoja de datos del fabricante", "the DC motor built from the manufacturer's datasheet values"),
  ("simular el motor con los valores de catálogo del fabricante", "simulate the motor with the maker's catalogue values"), "plant_dc_perm_ex_v2")
f("plant_pmsm_v1", ["pmsm"], ("la planta PMSM con saliencia", "the salient PMSM plant"), ("el pmsm saliente", "the salient pmsn"),
  ("el motor de imanes con inductancias distintas en d y q", "the magnet motor with different d and q inductances"),
  ("dar un escalón de corriente al PMSM", "apply a current step to the PMSM"), "plant_dc_perm_ex_v2")
f("plant_vsc_dpc_v1", ["vsc_dpc"], ("la planta VSC con filtro L-C", "the VSC with L-C filter plant"), ("el vsc con filtro lc", "the vsc with lc filtr"),
  ("el convertidor que inyecta potencia a la red a través de un filtro", "the converter that feeds power to the grid through a filter"),
  ("simular el VSC con otra potencia de referencia", "simulate the VSC with another power reference"), "plant_buck_v1")
f("plant_buck_v1", ["dcdc_converters"], ("el buck síncrono promediado", "the averaged synchronous buck"), ("el buk sincrono", "the syncronous buck"),
  ("el convertidor reductor modelado con valores medios", "the step-down converter modelled with averaged values"),
  ("cambiar la tensión de salida del buck", "change the buck's output voltage"), "plant_vsc_dpc_v1")
# ---------------------------------------------------------------------------------------------------- controllers
f("controller_PI", ["dc_motor", "dcdc_converters"], ("el controlador PI", "the PI controller"), ("el contorlador PI", "the PI controler"),
  ("el lazo clásico con parte proporcional e integral en cascada", "the classic cascaded loop with proportional and integral parts"),
  ("cambiar las ganancias del PI del motor DC", "change the PI gains of the DC motor"), "controller_MPC")
f("controller_MPC", ["dc_motor"], ("el MPC", "the MPC"), ("el MCP lineal", "the linear MCP"),
  ("el controlador que resuelve una optimización con el modelo en cada paso", "the controller that solves an optimisation with the model at every step"),
  ("usar control predictivo en el motor DC", "use predictive control on the DC motor"), "controller_PI")
f("controller_DPC", ["vsc_dpc"], ("el DPC", "the DPC controller"), ("el DCP neuronal", "the neural DCP"),
  ("el controlador neuronal del convertidor de red entrenado con un modelo diferenciable", "the neural controller of the grid converter trained through a differentiable model"),
  ("usar el controlador neuronal en el VSC", "use the neural controller on the VSC"), "controller_MPC")
f("controller_FOC_MTPA", ["pmsm"], ("el FOC con MTPA", "FOC with MTPA"), ("el FOC con MPTA", "FOC with MTAP"),
  ("el control vectorial que saca el máximo par por amperio", "the vector control that gets the most torque per ampere"),
  ("usar MTPA en el PMSM", "use MTPA on the PMSM"), "controller_FOC_naive")
f("controller_FOC_naive", ["pmsm"], ("el FOC con i_d = 0", "FOC with i_d = 0"), ("el foc con id cero", "FOC with id zero"),
  ("el control vectorial que deja la corriente de eje d en cero", "the vector control that keeps the d-axis current at zero"),
  ("comparar i_d = 0 con MTPA", "compare i_d = 0 with MTPA"), "controller_FOC_MTPA")
# ----------------------------------------------------------------------------------------------------------- jobs
f("job_scenario_sweep", ["experiment_runs"], ("el barrido de escenarios", "the scenario sweep"), ("el barido de escenarios", "the scenario swep"),
  ("correr muchas simulaciones cambiando una condición cada vez", "run many simulations changing one condition each time"),
  ("barrer la velocidad de 50 a 300 rad/s en un solo trabajo", "sweep the speed from 50 to 300 rad/s in one job"), "job_controller_tuning")
f("job_plecs_sweep", ["plecs_plant_studio"], ("el barrido PLECS", "the PLECS sweep"), ("el barrido plecks", "the plecks sweep"),
  ("generar datos corriendo el circuito del otro simulador muchas veces", "generate data by running the other simulator's circuit many times"),
  ("generar un dataset desde PLECS", "generate a dataset from PLECS"), "job_surrogate_fit")
f("job_controller_tuning", ["tuning_studio"], ("el trabajo de sintonía", "the tuning job"), ("el trabajo de sintonia de controldor", "the controler tuning job"),
  ("dejar corriendo la búsqueda de ganancias en segundo plano", "leave the gain search running in the background"),
  ("lanzar una sintonía con NSGA-II", "launch a tuning with NSGA-II"), "job_rl_training")
f("job_rl_training", ["rl_lab"], ("el entrenamiento de RL", "the RL training job"), ("el entrenamineto RL", "the RL trainig job"),
  ("el trabajo que entrena al agente y lo compara con los controladores clásicos", "the job that trains the agent and compares it with the classical controllers"),
  ("entrenar un agente DDPG", "train a DDPG agent"), "job_controller_tuning")
f("job_surrogate_fit", ["plecs_plant_studio"], ("el ajuste de modelo sustituto", "the surrogate fit"), ("el ajuste de surogado", "the surogate fit"),
  ("ajustar un modelo rápido que imita al circuito simulado", "fit a fast model that imitates the simulated circuit"),
  ("crear una planta sustituta desde un barrido", "make a surrogate plant from a sweep"), "job_plecs_sweep")
f("job_classifier_training", ["ai_diagnostics"], ("el entrenamiento de clasificador", "the classifier training job"), ("el entrenamiento de clasificdor", "the clasifier training"),
  ("simular una grilla de condiciones y entrenar con eso un detector de fallas", "simulate a grid of conditions and train a fault detector on it"),
  ("entrenar un clasificador mío", "train a classifier of my own"), "job_rl_training")
f("job_fmu_fetch", ["plecs_plant_studio"], ("la descarga de FMU", "the FMU download"), ("la descarga de FUM", "the FMU donwload"),
  ("bajar los modelos ya compilados del otro simulador", "get the prebuilt models of the other simulator"),
  ("descargar las FMU precompiladas", "download the prebuilt FMUs"), "job_fmu_verification")
f("job_fmu_verification", ["plecs_plant_studio"], ("la verificación de FMU", "the FMU verification"), ("la verificacion de FUM", "the FMU verifcation"),
  ("los chequeos que se hacen antes de publicar un modelo externo como planta", "the checks run before an external model is published as a plant"),
  ("verificar mi FMU antes de usarla", "check my FMU before using it"), "job_fmu_fetch")
f("job_selftest", ["experiment_runs"], ("la autoprueba del worker", "the worker self-test"), ("la autoprueba del worekr", "the worker selftets"),
  ("la prueba que comprueba que el proceso de fondo funciona sin física", "the check that the background process works, without physics"),
  ("comprobar que el worker responde", "check that the worker answers"), "job_scenario_sweep")
# ------------------------------------------------------------------------- features not yet an entry of the map
f("feature:plecs", ["plecs_plant_studio", "job_plecs_sweep"], ("PLECS", "PLECS"), ("PLCS", "plecks"),
  ("el simulador de electrónica de potencia comercial de Plexim", "Plexim's commercial power electronics simulator"),
  ("usar PLECS sin licencia", "use PLECS without a licence"), "feature:openmodelica_fmu")
f("feature:openmodelica_fmu", ["plecs_plant_studio", "job_fmu_fetch", "job_fmu_verification"], ("OpenModelica con FMU", "OpenModelica through FMU"),
  ("open modelika", "openmodelika fmu"), ("el simulador libre de Modelica exportado como unidad de co-simulación", "the free Modelica simulator exported as a co-simulation unit"),
  ("subir una FMU hecha en OpenModelica", "upload an FMU made in OpenModelica"), "feature:plecs")
f("feature:fault_diagnosis", ["ai_diagnostics"], ("el diagnóstico de fallas", "fault diagnosis"), ("el diagnostico de falas", "fault diagnossis"),
  ("detectar daños en los rodamientos a partir de corriente y vibración", "detect bearing damage from current and vibration"),
  ("detectar una falla de pista externa", "detect an outer race fault"), "feature:export_esp32")
f("feature:export_esp32", ["edge_deployment"], ("la exportación a ESP32", "the ESP32 export"), ("exportar a ESP23", "export to esp 32"),
  ("llevar el clasificador al microcontrolador barato con Wi-Fi", "put the classifier on the cheap Wi-Fi microcontroller"),
  ("correr el clasificador en una ESP32", "run the classifier on an ESP32"), "feature:export_rpi5")
f("feature:export_rpi5", ["edge_deployment"], ("la exportación a Raspberry Pi 5", "the Raspberry Pi 5 export"), ("exportar a raspbery pi 5", "export to raspbery pi5"),
  ("llevar el modelo a la computadora pequeña con Linux", "put the model on the small Linux computer"),
  ("usar el modelo en una Raspberry Pi", "use the model on a Raspberry Pi"), "feature:export_c2000")
f("feature:export_c2000", ["edge_deployment"], ("la exportación a C2000", "the C2000 export"), ("exportar a C200", "export to TI C2OOO"),
  ("llevar el modelo al microcontrolador de Texas Instruments para accionamientos", "put the model on the Texas Instruments motor control chip"),
  ("generar el código C para la LAUNCHXL-F28379D", "generate the C code for the LAUNCHXL-F28379D"), "feature:export_esp32")
f("feature:assistant_cloud", ["assistant"], ("el modo nube del asistente", "the assistant's cloud mode"), ("el modo nuve del asistente", "the asistant cloud mode"),
  ("usar un modelo de lenguaje en línea con mi propia clave en vez del local", "use an online language model with my own key instead of the local one"),
  ("usar mi propia API key en el asistente", "use my own API key in the assistant"), "feature:mcp")
f("feature:mcp", ["assistant"], ("el servidor MCP", "the MCP server"), ("el servidor MPC de spade", "the MCP sever"),
  ("conectar SPADE a Claude Desktop u otro cliente para que lo use como herramienta", "connect SPADE to Claude Desktop or another client so it uses it as a tool"),
  ("usar SPADE desde Claude Code", "use SPADE from Claude Code"), "feature:assistant_cloud")
f("feature:spade_doctor", [], ("spade doctor", "spade doctor"), ("spade docter", "spade doctr"),
  ("el comando que revisa si mi computador tiene todo lo necesario", "the command that checks whether my computer has everything it needs"),
  ("revisar mi instalación desde la terminal", "check my installation from the terminal"), "feature:spade_gui")
f("feature:spade_gui", [], ("el comando spade gui", "the spade gui command"), ("spade gu1", "spade guí command"),
  ("el comando que abre la interfaz gráfica en el navegador", "the command that opens the graphical interface in the browser"),
  ("abrir la interfaz en otro puerto", "open the interface on another port"), "feature:spade_doctor")
f("feature:gym_envs", ["rl_lab"], ("los entornos Gymnasium", "the Gymnasium environments"), ("los entornos gymnasyum", "the gymnasim envs"),
  ("las plantas empaquetadas para usarlas desde mi propio código de aprendizaje por refuerzo", "the plants packaged to use from my own reinforcement learning code"),
  ("usar las plantas de SPADE con Stable-Baselines3", "use SPADE's plants with Stable-Baselines3"), "rl_lab")

#: things SPADE does not have (expected: not documented / not available), written for this matrix
MISSING = [
    ("es", "¿SPADE se conecta a Simulink en vivo?"), ("en", "Can SPADE connect live to Simulink?"),
    ("es", "¿Puedo leer datos de un PLC por Modbus desde SPADE?"), ("en", "Is there a Modbus link to read a PLC from SPADE?"),
    ("es", "¿Tiene SPADE un modo para motores de inducción con control escalar V/f?"), ("en", "Does SPADE have V/f scalar control for induction motors?"),
    ("es", "¿Se puede exportar el controlador a VHDL para una FPGA?"), ("en", "Can I export a controller to VHDL for an FPGA?"),
    ("es", "¿SPADE trae un osciloscopio que lea mi hardware por USB?"), ("en", "Does SPADE have an oscilloscope view that reads my hardware over USB?"),
    ("es", "¿Hay un módulo de baterías y estado de carga?"), ("en", "Is there a battery and state-of-charge module?"),
    ("es", "¿Puedo simular paneles solares con MPPT?"), ("en", "Can I simulate solar panels with MPPT?"),
    ("es", "¿SPADE tiene una app móvil?"), ("en", "Is there a mobile app for SPADE?"),
    ("es", "¿Se integra con LabVIEW?"), ("en", "Does it integrate with LabVIEW?"),
    ("es", "¿Puedo hacer análisis térmico del motor en SPADE?"), ("en", "Can SPADE do a thermal analysis of the motor?"),
]
