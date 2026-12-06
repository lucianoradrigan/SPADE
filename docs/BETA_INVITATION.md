# Invitation to test SPADE (ready to copy)

A short text for the maintainer to paste into an e-mail or a message. **It has not been sent to anyone.** Decision of Luciano Radrigan, 2026-12-06 (round "closing stage 1", task E2). The English version comes first and the Spanish one after it.

Before sending it, check that the version and the link still match the latest release (here: `v0.3.0`, the stable release that closes stage 1; the beta reports of stage 2 are made on it).

---

## English

**Subject:** Can you test SPADE for 20 minutes?

Hi,

I am looking for a few people to try **SPADE**, a free, open-source workbench that simulates electric drives (DC motor, PMSM, converters), tunes their controllers and diagnoses simulated faults with small neural networks. It also has an experimental assistant that sets up simulations from a request written in your own words.

**Everything SPADE shows is simulated.** No result is a measurement of a real machine, and the assistant can be wrong.

- **Version:** SPADE v0.3.0, <https://github.com/lucianoradrigan/SPADE/releases/tag/v0.3.0>
- **Install guide (Linux, Windows, macOS):** <https://github.com/lucianoradrigan/SPADE/blob/v0.3.0/docs/INSTALL.md> (`git checkout v0.3.0`)
- **What to do:** five short tasks, about **20 minutes**, described in <https://github.com/lucianoradrigan/SPADE/blob/v0.3.0/docs/BETA_TESTING.md>:
  1. check your computer with `spade doctor`;
  2. run a simulation;
  3. run a diagnosis;
  4. ask the assistant for a simulation;
  5. ask the assistant for a goal (a tuning).

**What you need:**
- 16 GB of RAM and about 10 GB of disk.
- For the local assistant: an **NVIDIA GPU with 8 GB of VRAM or more**, or a **Mac with Apple Silicon and 16 GB** (the Mac has not been measured yet, so your report is especially useful).
- **No GPU?** Tasks 1–3 need none. For tasks 4 and 5 you can use a cloud model with **your own API key** (Anthropic, OpenAI, Google Gemini); it is billed to your account, and only the chat and the simulated results are sent.

**How to send your report:** run `spade doctor --report`, then open a GitHub issue with the **"Beta report"** template: <https://github.com/lucianoradrigan/SPADE/issues/new?template=beta_report.yml>. You need a free GitHub account.
**The issue is public:** do not include personal data, API keys or anything private. Open the zip and read it before attaching it.

Thank you!
Luciano Radrigan

---

## Español

**Asunto:** ¿Puedes probar SPADE durante 20 minutos?

Hola:

Busco a algunas personas para probar **SPADE**, una plataforma libre y de código abierto que simula accionamientos eléctricos (motor DC, PMSM, convertidores), sintoniza sus controladores y diagnostica fallas simuladas con redes neuronales pequeñas. También tiene un asistente experimental que prepara simulaciones a partir de un pedido escrito con tus palabras.

**Todo lo que muestra SPADE es simulado.** Ningún resultado es una medición de una máquina real, y el asistente puede equivocarse.

- **Versión:** SPADE v0.3.0, <https://github.com/lucianoradrigan/SPADE/releases/tag/v0.3.0>
- **Guía de instalación (Linux, Windows, macOS, en inglés):** <https://github.com/lucianoradrigan/SPADE/blob/v0.3.0/docs/INSTALL.md> (`git checkout v0.3.0`)
- **Qué hacer:** cinco tareas cortas, unos **20 minutos**, descritas en <https://github.com/lucianoradrigan/SPADE/blob/v0.3.0/docs/BETA_TESTING.md>:
  1. revisar tu computador con `spade doctor`;
  2. correr una simulación;
  3. correr un diagnóstico;
  4. pedirle una simulación al asistente;
  5. pedirle un objetivo al asistente (una sintonía).

**Qué necesitas:**
- 16 GB de RAM y unos 10 GB de disco.
- Para el asistente local: una **GPU NVIDIA con 8 GB de VRAM o más**, o un **Mac con Apple Silicon y 16 GB** (el Mac todavía no se ha medido, así que tu reporte es especialmente útil).
- **¿Sin GPU?** Las tareas 1–3 no la necesitan. Para las tareas 4 y 5 puedes usar un modelo en la nube con **tu propia API key** (Anthropic, OpenAI, Google Gemini); se cobra a tu cuenta, y solo se envían la conversación y los resultados simulados.

**Cómo enviar tu reporte:** corre `spade doctor --report` y abre un issue en GitHub con la plantilla **"Beta report"**: <https://github.com/lucianoradrigan/SPADE/issues/new?template=beta_report.yml>. Necesitas una cuenta gratuita de GitHub.
**El issue es público:** no incluyas datos personales, API keys ni nada privado. Abre el zip y revísalo antes de adjuntarlo.

¡Gracias!
Luciano Radrigan
