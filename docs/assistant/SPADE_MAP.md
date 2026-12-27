# SPADE map

Generated from the code. Names (es): `configs/assistant_synonyms.yaml`. All simulated.

## Pages

- **Overview** (es: Resumen; página de inicio; inicio; estado del espacio de trabajo) — URL / · src/driveflow/viz/app_pages/overview.py. Landing page: workspace checks, the engineering workflow, this session's runs, motor status (UNKNOWN until monitored) and a clickable system diagram. Steps: Open the Overview page (menu, or the URL /).

- **Experiment Runs** (es: Ejecuciones de experimentos; historial de experimentos; historial de corridas; corridas; cola de trabajos; comparar corridas) — URL /experiment_runs · src/driveflow/viz/app_pages/experiment_runs.py. Durable job queue and run history. Steps: Open the Experiment Runs page (menu, or the URL /experiment_runs). Press «Start local worker». See the result in «Config», «Metrics», «Artifacts» and «Logs».

- **DC Motor** (es: Motor DC; motor de corriente continua; motor CC) — URL /dc_motor · src/driveflow/viz/app_pages/dc_motor.py. Permanently excited DC motor with a PI or MPC speed controller, bearing-fault injection (current signature and synthetic vibration), KPIs, time… Steps: Open the DC Motor page (menu, or the URL /dc_motor). Choose «Controller» and «Fault condition». Press «Run simulation». See the result in «Time signals», «Spectrum (FFT)», «AI diagnosis» and «Operating envelope».

- **PMSM / FOC** (es: PMSM / FOC; motor síncrono de imanes permanentes; control por orientación de campo) — URL /pmsm · src/driveflow/viz/app_pages/pmsm.py. Salient PMSM with field-oriented current control near standstill: MTPA versus the naive i_d = 0 policy. Steps: Open the PMSM / FOC page (menu, or the URL /pmsm). Press «Generate PMSM cloud».

- **VSC / DPC** (es: VSC / DPC; convertidor fuente de tensión; inversor de red; control predictivo diferenciable) — URL /vsc_dpc · src/driveflow/viz/app_pages/vsc_dpc.py. Voltage source converter with an L-C filter under a trained DPC neural controller: tracking, complex plane and a dataset-upload evaluator. Steps: Open the VSC / DPC page (menu, or the URL /vsc_dpc). Press «Download full template (CSV)». See the result in «Tracking (time)», «Complex voltage plane», «Evaluate your dataset» and «Parameter Identification».

- **DC-DC Converters** (es: Convertidores DC-DC; convertidor reductor; convertidor buck; buck) — URL /dcdc_converters · src/driveflow/viz/app_pages/dcdc_converters.py. Averaged synchronous buck under a PI cascade, and a DAB modulation selector whose simulation needs PLECS. Steps: Open the DC-DC Converters page (menu, or the URL /dcdc_converters). Press «Generate Buck scenario». See the result in «Buck» and «DAB».

- **PLECS Plant Studio** (es: Estudio de plantas PLECS; importar modelo PLECS; plantas PLECS; FMU; PLECS; OpenModelica; importar FMU) — URL /plecs_plant_studio · src/driveflow/viz/app_pages/plecs_plant_studio.py. Datasets from PLECS Standalone RPC sweeps (needs a local PLECS licence), surrogate plants fitted to them, and FMUs from OpenModelica or PLECS… Steps: Open the PLECS Plant Studio page (menu, or the URL /plecs_plant_studio). Choose «Plant». Press «Open log in Experiment Runs». See the result in «My Plants», «Create Plant», «Compare with SPADE» and «Connection & Diagnostics».

- **Tuning Studio** (es: Estudio de sintonía; sintonizar controlador; ajuste de ganancias; sintonía) — URL /tuning_studio · src/driveflow/viz/app_pages/tuning_studio.py. PSO, Bayesian and NSGA-II tuning of the DC-motor speed PI, and PSO / Bayesian tuning of the buck PI, on a tuning grid, compared with the baseline on… Steps: Open the Tuning Studio page (menu, or the URL /tuning_studio). Choose «Plant and controller» and «Method». Press «Start tuning».

- **RL Lab** (es: Laboratorio de RL; aprendizaje por refuerzo) — URL /rl_lab · src/driveflow/viz/app_pages/rl_lab.py. DQN and DDPG on SPADE's Gymnasium environments, benchmarked against the classical controllers on the same grid. Steps: Open the RL Lab page (menu, or the URL /rl_lab). Choose «Environment (registered Gymnasium ID)» and «Algorithm». Press «Preview on baseline episode». See the result in «Environment», «Reward», «Training» and «Benchmark».

- **Motor Twin** (es: Gemelo de motor) — URL /motor_twin · src/driveflow/viz/app_pages/motor_twin.py. PMSM drive. Steps: Open the Motor Twin page (menu, or the URL /motor_twin). Choose «Run length (s)» and «Injected fault». Press «Run motor twin».

- **AI Diagnostics** (es: Diagnóstico con IA; clasificador de fallas) — URL /ai_diagnostics · src/driveflow/viz/app_pages/ai_diagnostics.py. Evaluate a fault classifier (the promoted one or another on this machine) on a sample run or an uploaded file, or train a classifier on a custom… Steps: Open the AI Diagnostics page (menu, or the URL /ai_diagnostics). Choose «Controller» and «Fault condition». Press «Example (CSV)». See the result in «Evaluate a model» and «Train a model».

- **Edge Deployment** (es: Despliegue en el borde; exportar a microcontrolador) — URL /edge_deployment · src/driveflow/viz/app_pages/edge_deployment.py. One tab per board (ESP32, Raspberry Pi 5, TI C2000): scope and limits, model download, C2000 export, inference code generated from the run and a… Steps: Open the Edge Deployment page (menu, or the URL /edge_deployment). Press «Export to C2000». See the result in «Python», «C++», «ESP32» and «Raspberry Pi 5».

- **Transfer Learning** (es: Aprendizaje por transferencia; transferir modelo) — URL /transfer_learning · src/driveflow/viz/app_pages/transfer_learning.py. Four-step gated wizard (data, setup, validate, promote) that adapts the promoted model, another local model or an imported Keras model, by full or… Steps: Open the Transfer Learning page (menu, or the URL /transfer_learning). Choose «Model file (.keras / .h5)» and «Input channels, in the model's input order». Press «Import model».

- **Model Registry** (es: Registro de modelos; modelos entrenados; versiones de modelos; clasificadores entrenados) — URL /model_registry · src/driveflow/viz/app_pages/model_registry.py. Every model run on disk: status from evidence, lineage, gate, artifacts with SHA-256, audit findings, edge-export lifecycle and rollback. Steps: Open the Model Registry page (menu, or the URL /model_registry). Choose «Domain» and «Platform / tier». Press «Download C2000 kit (.zip)». See the result in «Overview», «Artifacts», «Metrics» and «Lineage».

- **Assistant** (es: Asistente; chat; asistente conversacional) — URL /assistant · src/driveflow/viz/app_pages/assistant.py. Chat with SPADE's local assistant (Ollama): it configures and launches simulations and controller tuning after your confirmation (Run button or a yes… Steps: Open the Assistant page (menu, or the URL /assistant). Press «Run».

- **Monitoring** (es: Monitoreo; monitorización; supervisión) — URL /monitoring · src/driveflow/viz/app_pages/monitoring.py. SIMULATED monitoring: agent consensus, status from all active alerts, motor status and acknowledgement. Steps: Open the Monitoring page (menu, or the URL /monitoring). Choose «Fault condition» and «Domain». Press «Run monitoring».

- **Alert History** (es: Historial de alertas; alertas) — URL /alert_history · src/driveflow/viz/app_pages/alert_history.py. Filterable, exportable alert log. Steps: Open the Alert History page (menu, or the URL /alert_history). Choose «Domain» and «Severity». Press «Export CSV».

- **Documentation** (es: Documentación; ayuda; guías) — URL /documentation · src/driveflow/viz/app_pages/documentation.py. Status semantics, data formats and known limitations. Steps: Open the Documentation page (menu, or the URL /documentation). See the result in «Status & sources», «Data formats», «Known limitations» and «Platform».

- **Algorithm Guide** (es: Guía de algoritmos; qué algoritmo usar) — URL /algorithm_guide · src/driveflow/viz/app_pages/algorithm_guide.py. Three questions lead to an algorithm family, its assumptions and limits, and the SPADE page that implements it. Steps: Open the Algorithm Guide page (menu, or the URL /algorithm_guide). Choose «1 · Life-cycle phase» and «2 · Task».

## Features without a page of their own

- **PLECS** (es: PLECS; PLECS de Plexim) — page PLECS Plant Studio. PLECS Standalone (Plexim) as a source of external plants, in PLECS Plant Studio: RPC…

- **OpenModelica FMU plants** (es: OpenModelica; FMU de OpenModelica; Modelica) — page PLECS Plant Studio. OpenModelica FMUs (FMI 2.0 Co-Simulation, run with fmpy, the [fmu] extra) published as…

- **Fault diagnosis** (es: diagnóstico de fallas) — page AI Diagnostics. Bearing-fault classifiers (healthy, outer race, inner race, ball, cage; ball and cage…

- **Export to ESP32** (es: exportación a ESP32; ESP32) — page Edge Deployment. Edge Deployment exports a classifier for an ESP32 as an 8-bit quantized TFLite model with…

- **Export to Raspberry Pi 5** (es: exportación a Raspberry Pi 5; Raspberry Pi; Raspberry Pi 5) — page Edge Deployment. Edge Deployment exports a float TFLite model with Python and C++ example code for a…

- **Export to TI C2000** (es: exportación a C2000; C2000; TI C2000; LAUNCHXL-F28379D) — page Edge Deployment. Edge Deployment (and experiments/export_c2000.py) generates plain float32 C for the TI…

- **Assistant cloud mode** (es: modo nube del asistente; modo nube) — page Assistant. An option of the assistant, never the default: the user's own API key behind the [cloud]…

- **MCP server** (es: servidor MCP; MCP; spade mcp; Claude Desktop; Claude Code) — page Assistant. spade mcp runs SPADE's MCP server over stdio, for MCP clients such as Claude Desktop or…

- **spade doctor** (es: spade doctor). spade doctor [--json] checks this computer: operating system, Python 3.11–3.12, the…

- **spade gui** (es: spade gui; comando spade gui). spade gui [--port 8501] [--host 127.0.0.1] [--browser] opens SPADE's graphical interface…

- **Gymnasium environments** (es: entornos Gymnasium; Gymnasium; entornos de gym; Stable-Baselines3) — page RL Lab. SPADE's plants registered as Gymnasium environments (ids such as SPADE/DcMotor-v0…

## Modules (src/driveflow)

- **driveflow.agents** (es: agentes de detección de anomalías) — src/driveflow/agents/. Simulation-Based Agents for SPADE/driveflow.

- **driveflow.ai** (es: registro y carga de modelos de IA) — src/driveflow/ai/.

- **driveflow.analysis** (es: análisis espectral) — src/driveflow/analysis/.

- **driveflow.assistant** (es: código del asistente) — src/driveflow/assistant/. SPADE assistant (round Assistant, phase 1): a conversational helper that configures simulations.

- **driveflow.control** (es: controladores) — src/driveflow/control/. Controllers acting on a simulated plant.

- **driveflow.datagen** (es: generación de datos; corridas de simulación) — src/driveflow/datagen/. Orchestrates simulation runs (SCMLSystem + a controller + BearingFaultLoad + VibrationSynthesizer) into a labeled, Parquet-exported dataset.

- **driveflow.envs** (es: entornos Gymnasium) — src/driveflow/envs/. Gymnasium environments over SPADE's plants (expansion task E1). Importing this package registers the SPADE/* IDs (see registry.py).

- **driveflow.fmu** (es: FMU precompiladas) — src/driveflow/fmu/. Prebuilt OpenModelica FMUs of SPADE (round PLECS/OpenModelica, task B8). ``python -m driveflow.fmu fetch [--release TAG] [--model NAME]…

- **driveflow.integrations** (es: integraciones externas) — src/driveflow/integrations/.

- **driveflow.jobs** (es: cola de trabajos y worker) — src/driveflow/jobs/. Durable job queue and worker (expansion task E0). The worker runs in its own process: ``python -m driveflow.jobs.worker``. Nothing here imports…

- **driveflow.models** (es: clasificadores de diagnóstico) — src/driveflow/models/. Fase C (INSTRUCTIONS.md Sec. 5): diagnosis classifiers/regressor ported from paper_federative, trained on driveflow's own simulated dataset.

- **driveflow.monitoring** (es: capa de monitoreo) — src/driveflow/monitoring/. Monitoring layer for the cross-domain AI layer (docs/design_ai_layer_transversal.md). Rule schemas/YAML live in monitoring.rules; the rule-evaluating…

- **driveflow.optim** (es: optimización) — src/driveflow/optim/.

- **driveflow.runs** (es: experimentos y corridas persistentes) — src/driveflow/runs/. Persistent experiments, runs, plant profiles and approvals (expansion task E0).

- **driveflow.sim** (es: simulación física) — src/driveflow/sim/. Physical simulation layer: motors, converters, loads, supplies, solvers, SCMLSystem.

- **driveflow.twin** (es: paquete del gemelo) — src/driveflow/twin/. PMSM motor twin.

- **driveflow.validation** (es: banco de validación) — src/driveflow/validation/. Validation bench: reusable building blocks for the stability/performance test battery (tests/simulation, tests/control) and…

- **driveflow.viz** (es: interfaz gráfica) — src/driveflow/viz/. Visualization/interface layer -- Fase E (INSTRUCTIONS.md Sec. 7), pulled forward and scoped down to Fase A + B in dashboard.py. Not a library import…

## Plants

- **dc_perm_ex_v1** (es: motor DC de imanes permanentes v1 (congelado)) — controllers MPC, PI. Permanently excited DC motor from gym-electric-motor, one-quadrant converter on a 65 V supply, PI or MPC speed control; motor, supply, limits…

- **dc_pmg132_v1** (es: motor PMG 132 v1 (congelado); PMG 132 v1; PMG 132 congelado) — controllers MPC, PI. The same plant structure with the Perm-Motor PMG 132 datasheet values at 60 V (S-20): psi_e 0.181, rated 110 A, 20 N*m, 2870 min^-1.

- **dc_perm_ex_v2** (es: motor DC de imanes permanentes v2; motor DC de serie) — controllers MPC, PI. The dc_perm_ex_v1 motor, load, supply, controllers and fault / vibration models, with the one-quadrant converter in discontinuous conduction…

- **dc_pmg132_v2** (es: motor PMG 132 v2; motor PMG 132) — controllers MPC, PI. The dc_pmg132_v1 motor (Perm-Motor PMG 132 datasheet at 60 V) with the one-quadrant converter in discontinuous conduction (dcm_exact; S-21 corrected).

- **pmsm_v1** (es: PMSM con saliencia) — controllers FOC_MTPA, FOC_naive. dq current control near standstill with a large load inertia; MTPA or i_d = 0.

- **vsc_dpc_v1** (es: VSC con filtro L-C) — controllers DPC. Voltage source converter with an L-C filter driven by the trained DPC network.

- **buck_v1** (es: buck síncrono promediado) — controllers PI. Averaged synchronous buck converter under a PI cascade (voltage and current loops).

## Controllers

- **DPC** (es: control predictivo diferenciable; control predictivo neuronal; DPC; DPC neuronal) — plants vsc_dpc_v1. Differentiable predictive control (DPC): a neural network trained offline through a differentiable model of the VSC to track a rotating voltage…

- **FOC_MTPA** (es: FOC con máximo par por amperio; MTPA) — plants pmsm_v1. Splits the current magnitude into i_d and i_q on the maximum-torque-per-ampere locus.

- **FOC_naive** (es: FOC con i_d = 0; FOC ingenuo; FOC con id cero) — plants pmsm_v1. All the current on the q axis (i_d = 0); the naive policy compared with MTPA.

- **MPC** (es: control predictivo por modelo; MPC; MPC lineal) — plants dc_perm_ex_v1, dc_perm_ex_v2, dc_pmg132_v1, dc_pmg132_v2. One QP per step with an exact solver, interchangeable with the PI on the same DC plant.

- **PI** (es: controlador PI; proporcional integral) — plants buck_v1, dc_perm_ex_v1, dc_perm_ex_v2, dc_pmg132_v1, dc_pmg132_v2. Speed PI over a current PI for the DC motors, designed from the motor's parameters; voltage PI over a current PI for the buck.

## Job kinds

- **scenario_sweep** (es: barrido de escenarios; barrido de simulaciones). Runs one simulation per condition and saves one Parquet file per successful condition.

- **plecs_sweep** (es: barrido PLECS). One PLECS RPC simulation per condition on a PLECS batch profile; needs PLECS.

- **controller_tuning** (es: trabajo de sintonía de controlador). Runs PSO, Bayesian optimization or NSGA-II on the tuning grid, then evaluates the baseline and the candidates on the separate evaluation grid.

- **rl_training** (es: entrenamiento de RL). Trains a DQN or DDPG agent on a SPADE environment and benchmarks the final policy against the classical controllers.

- **surrogate_fit** (es: ajuste de modelo sustituto; ajuste de surrogado). Fits surrogate models to a completed PLECS sweep and publishes a surrogate Gymnasium environment.

- **classifier_training** (es: entrenamiento de clasificador). Simulates a condition grid and trains a classifier on it; the model is written as a candidate, nothing is promoted.

- **fmu_fetch** (es: descarga de FMU). Downloads prebuilt OpenModelica FMUs from a GitHub Release, verifying SHA-256 and the model version.

- **fmu_verification** (es: verificación de FMU). Runs the Plant Studio stage-6 checks of an OpenModelica FMU profile, one condition per check.

- **twin_sweep** (es: barrido del gemelo). Twin sweep.

- **twin_gate** (es: informe go/no-go). Go/no-go report.

- **twin_testbench** (es: banco largo). Bench run. It repeats an operating mode for hours.

- **selftest.steps** (es: autoprueba; autoprueba del worker). Worker self-test without physics, used by the tests and by 'Check worker' in the GUI.

## Assistant tools

- **set_mode** (es: fijar modo). Set what the user wants: 'configuration' (simulate something concrete), 'objective' (find controller settings that meet requirements) or 'question'…

- **recommend_plant** (es: recomendar planta). Which SPADE plant fits what the user describes, or that it cannot be simulated and the closest substitute.

- **describe_plant** (es: describir planta). Fields a plant lets you configure: units, conventions, ranges, defaults, importance; for DC motors, the stock motor.

- **suggest_value** (es: sugerir valor). A suggested value for one field of the draft's plant, with its rule and source; value null means: ask the user without suggesting.

- **update_draft** (es: actualizar borrador). Change the draft with a list of operations (applied all or none). Returns the draft status: what is missing, invalid, the cost.

- **validate_draft** (es: validar borrador). Full status of the draft: missing required and important fields, defaults used, invalid experiments, derived values, cost, limits.

- **estimate_cost** (es: estimar costo). Number of simulations and estimated CPU time of the draft, and whether it is within the limits.

- **propose_experiments** (es: proponer experimentos). Freeze the ready draft as the proposal: returns the experiment table to show the user.

- **run_experiments** (es: lanzar experimentos). Launch the proposed experiments as one job. Only works after the user confirmed the proposal.

- **get_job_status** (es: estado del trabajo). Progress of a launched job (default: the last one).

- **summarize_results** (es: resumir resultados). KPIs per experiment of a finished job, computed by SPADE (SIMULATED).

- **describe_tunable** (es: describir parámetros sintonizables). What can be tuned from the chat: parameters and ranges, algorithms, objectives, requirement metrics and defaults.

- **update_objective** (es: actualizar objetivo). Write the objective specification: the user's requirements (each threshold with the unit the user wrote), objective J or J_effort, algorithm and…

- **propose_tuning** (es: proponer sintonía). Freeze the complete objective specification as the proposal to show the user; then ask for confirmation.

- **run_tuning** (es: lanzar sintonía). Launch the proposed tuning job. Only works after the user confirmed the proposal.

- **check_requirements** (es: verificar requisitos). For a finished tuning job: met / not met and margin of every requirement, for the baseline and each candidate, on the evaluation grid.

- **explain_spade** (es: explicar SPADE). What a SPADE page, plant, controller, job or algorithm family does, its assumptions and limits, from SPADE's own catalog.

- **search_docs** (es: buscar en la documentación). Search SPADE's documentation (docs/, README) for a question such as why something is limited; returns snippets with file and section.
