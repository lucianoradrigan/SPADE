// The test bench: it joins the engine (in its Worker), the scene, the screens, the controls and the timeline.
import { configBytes, startEngine } from "./engine.js";
import { buildWorld } from "./world.js";
import { PHASE_TEXT, createScreens, fixed } from "./screens.js";
import { RATES, createControls } from "./controls.js";
import { clock, createTimeline } from "./timeline.js";
import { createCards } from "./cards.js";
import { createTour } from "./tour.js";
const benches = new WeakMap();
const VIEW_OF = { motor: "motor", shaft: "shaft", torque: "shaft", load: "load", drive: "drive", screen: "screen", encoder: "motor", accelerometer: "motor" };
const HINT = ["Everything is off. Power on charges the bus.", "The bus is charging.", "The bus is charged. Run starts the motor.", "The motor follows its reference.", "Controlled stop: the motor brakes and then the output opens.", "A protection opened the output. Rearm, and then Run.", "Emergency stop: the output is open and the motor coasts. Rearm, and then Run.", "Looking for the angle: two fields 90° apart, and a slow turn until the index. A study, not in the firmware."];
const from64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

function createBench(root, component) {
  const $ = (s) => root.querySelector(s), data = component.data, reduced = matchMedia("(prefers-reduced-motion: reduce)").matches, base = from64(data.config);
  const S = { names: [], v: null, frame: null, overview: null, phase: -1, rate: 1, playing: true, review: false, stepped: false, waiting: false, ready: false, shown: 0, turns: 0, lastPaint: 0, lastText: 0, lastScene: 0, every: 0, lastOverview: 0, world: null, screens: null, look: { guard: true, xray: false }, fps: { t: 0, n: 0, low: 0 }, quality: "auto", dead: false, raf: 0, board: "c2000", opened: null, opening: null, powered: false, error: "" };
  const trips = (mask) => Object.entries(data.trips).filter(([b]) => mask & Number(b)).map(([, n]) => n.replaceAll("_", " "));
  const say = (t) => { const m = $(".tb-msg"); m.textContent = t || ""; m.hidden = !t; };
  const engine = startEngine(receive);
  const send = (type, more = {}, move) => engine.send({ type, ...more }, move);

  // ---------------------------------------------------------------- what the controls ask for
  const act = {
    command(name, a = 0, b = 0, c = 0) {
      if (!S.ready) return;
      if (S.review) act.present();
      if (name === "power") S.powered = true;
      send("command", { id: data.commands[name], a, b, c });
      if (!S.playing && ["power", "run", "stop", "rearm", "estop"].includes(name)) play(true);
    },
    fresh: () => S.ready && !S.powered && !S.opened,
    restart() { S.opened = null; restart(); },
    rate(r) { S.rate = r; send("rate", { rate: r }); controls.pressed("rate", r); if (S.review) play(true); pace(); },
    play() { play(!S.playing); },
    step() { play(false); S.stepped = true; send("step", { n: 1 }); },
    zoom() { const at = timeline.cursor(), k = Math.round((at === null ? S.v.t : at) * 1e4); S.review = true; S.rate = 0.01; controls.pressed("rate", 0.01); send("rate", { rate: 0.01 }); send("zoom", { k, n: 2000 }); S.playing = true; $('[data-do="play"]').textContent = "Pause"; pace(); },
    present() { S.review = false; timeline.at(null); send("live"); play(false); $(".tb-where").textContent = ""; },
    view(v) { if (S.world) S.world.go(v); controls.pressed("view", v); },
    look(n) { S.look[n] = !S.look[n]; controls.toggled(n, n === "guard" ? !S.look.guard : S.look.xray); },
    quality(q) { S.quality = q; if (S.world && q !== "auto") S.world.quality(q === "low"); },
    save() { $(".tb-saved").textContent = "Saving…"; send("save", { columns: 500 }); },
  };
  data.torque_control = () => S.setup().control === "torque";
  const controls = createControls(root, data, act), cards = createCards(root, data, trips, (on) => { root.classList.toggle("tb-card-open", on); if (S.world) S.world.fit(); });
  const timeline = createTimeline(root, getComputedStyle(root), { events: data.event_text, align: data.align_reasons, trips, faults: Object.fromEntries(data.faults.map((f) => [f.code, f.name])), segment: (i) => { const s = controls.setup().segments[i]; return s ? `${i + 1} (${s.name})` : i + 1; }, refused: (id, p) => `${Object.keys(data.commands).find((k) => data.commands[k] === id)} while ${PHASE_TEXT[p] ? PHASE_TEXT[p].toLowerCase() : p}` },
    (t) => { S.review = true; S.playing = false; $('[data-do="play"]').textContent = "Play"; send("seek", { k: Math.round(t * 1e4) }); pace(); });

  const tour = createTour(root, {
    view: act.view, rate: act.rate, present: act.present, press: act.command, untouched: act.fresh, loaded: () => Math.abs(S.v.torque) > 40, pause: (on) => play(!on),
    fresh(mode) { S.opened = null; controls.open({ ...data.setup, topology: "T3", mode, total_s: data.modes[mode].total_s, segments: data.modes[mode].segments }); restart(); },
    board,
    card(id) { if (id) cards.open(id, S.v); else cards.close(); },
    trip() { const e = timeline.events().filter((x) => x.event === "trip").pop(); if (e) { timeline.at(e.t_s); act.zoom(); } },
  }, () => S.v || {});

  function restart() {
    send("reset", { config: configBytes(base, data.fields, controls.setup(), data.tables) }); timeline.clear(); Object.assign(S, { phase: -1, overview: null, review: false, turns: 0, powered: false });
    controls.applied(); $(".tb-saved").textContent = ""; $(".tb-where").textContent = ""; send("rate", { rate: S.rate }); play(true);
  }
  // ---------------------------------------------------------------- the board in the main place. It changes what is seen, never the run
  const BOARDS = Object.fromEntries(Object.entries(data.scene.boards).filter(([, b]) => b.title)), chooser = $("[data-board]"), ask_box = $(".tb-ask"), rank = (t) => Number(t[1]), included = (id) => rank(S.setup().topology) >= rank(BOARDS[id].needs);
  chooser.append(...Object.entries(BOARDS).map(([id, b]) => { const o = document.createElement("option"); o.value = id; o.textContent = b.title; return o; }));
  function showBoard(id, note = "") { S.board = id; chooser.value = id; root.dataset.mainBoard = id; ask_box.hidden = true; $(".tb-board > p").textContent = `${id === "c2000" ? "" : `The C2000 still runs the current loop. This board: ${BOARDS[id].task}.`}${note ? ` ${note}` : ""}`; if (S.world) S.world.choose(id); }
  function board(id) {
    if (!BOARDS[id] || !S.ready) return;
    if (included(id)) { showBoard(id); act.view("board"); if (S.v) cards.open(id, S.v); return; }
    if (act.fresh()) return withBoards(id);                       // nothing was started: there is nothing to lose
    S.asked = id; chooser.value = S.board; ask_box.querySelector("p").textContent = `The ${BOARDS[id].title} needs the set-up ${data.topology_text[BOARDS[id].needs]}, and that is a new run. The present run is lost unless you save it first.`; ask_box.hidden = false; ask_box.querySelector("button").focus({ preventScroll: true });
  }
  function withBoards(id) { controls.topology(BOARDS[id].needs); S.opened = null; restart(); showBoard(id, `New run with ${data.topology_text[BOARDS[id].needs].slice(0, 2)}.`); act.view("board"); if (S.v) cards.open(id, S.v); }
  function checkBoard() { ask_box.hidden = true; if (included(S.board)) return; const was = S.board; showBoard("c2000", `The set-up has no ${BOARDS[was].title}.`); if (cards.shown() === was) cards.open("c2000", S.v); if (S.world) S.world.fit(); }
  chooser.addEventListener("change", () => board(chooser.value));
  ask_box.querySelector('[data-ask="yes"]').addEventListener("click", () => { withBoards(S.asked); chooser.focus({ preventScroll: true }); });
  ask_box.querySelector('[data-ask="no"]').addEventListener("click", () => { ask_box.hidden = true; chooser.focus({ preventScroll: true }); });
  function insets() {                                            // the part of the picture that the texts leave free, in pixels
    const stage = $(".tb-stage").getBoundingClientRect(), under = (s) => { const e = $(s), r = e.getBoundingClientRect(); return r.height ? r : null; }, top = under(".tb-board"), views = under(".tb-tour") || under(".tb-views"), card = under(".tb-card");
    const below = card && card.width > 0.8 * stage.width, low = Math.min(views ? views.top : stage.bottom, below ? card.top : stage.bottom);      // on a narrow screen the card is under the board
    return { left: 0, top: (top ? top.bottom - stage.top : 40) + 6, bottom: stage.bottom - low + 6, right: card && !below ? stage.right - card.left + 6 : 0 };
  }

  function play(on) { S.playing = on; S.stepped = false; send("play", { on }); $('[data-do="play"]').textContent = on ? "Pause" : "Play"; pace(); }
  function pace() {
    const f = S.frame, slow = S.rate > 0 && S.rate < 1, name = RATES.find(([r]) => r === S.rate)[1], got = f ? f.achieved : 0; let t;
    if (!S.playing) t = `Paused${S.review ? ", looking at a past instant" : ""}. The angle is the simulated one.`;
    else if (slow) t = `Slow motion ${name}. The rotation is the simulated one.`;
    else t = `${S.rate === 0 ? "As fast as this computer can" : name}${S.rate === 0 || got < 0.9 * S.rate && got > 0 ? `: ${got < 10 ? got.toFixed(1) : got.toFixed(0)}× now` : ""} · rotation shown slower than simulated`;
    if (!engine.worker) t += " · no Worker here: 10× at most";
    $(".tb-pace").textContent = t;
  }

  // ---------------------------------------------------------------- what the engine answers
  function receive(m) {
    if (S.dead) return;
    if (m.type === "ready") { Object.assign(S, { names: m.names, signals: m.signals, ready: true }); chooser.disabled = false; root.dataset.engine = engine.worker ? "worker" : "page"; controls.pressed("rate", 1); if (data.load) open(data.load); else restart(); if (S.still) say(S.still); else if (S.world) say(""); loop(); }
    else if (m.type === "frame") {
      S.waiting = false; S.frame = m; S.review = m.review;
      const v = {}; S.names.forEach((n, i) => { v[n] = m.v[i]; });
      Object.assign(v, { current: Math.hypot(v.i_d, v.i_q), source_a: v.v_dc > 1 ? v.p_motor / v.v_dc : 0, topology: Number(S.setup().topology[1]), bus_kind: S.setup().bus, trend: m.trend });
      if (m.overview) S.overview = { ...m.overview, signals: S.signals };
      S.v = v; timeline.add(m.events); if (m.overview) timeline.set(S.overview, m.live_k * 1e-4);
      if (m.review) timeline.at(m.k * 1e-4);
      if (v.phase !== S.phase && !m.review) { S.phase = v.phase; controls.phase(v.phase); }
    }
    else if (m.type === "paused") { play(false); }
    else if (m.type === "saved") { S.saved = m; component.setTriggerValue("saved", { setup: S.setup(), commands: m.commands, periods: m.periods, state_hash: m.hash, engine_sha256: data.engine_sha256, overview: { bin_s: m.overview.bin_s, n: m.overview.n, signals: S.signals, data: Array.from(m.overview.data, (x) => +x.toPrecision(6)) }, events: timeline.events(), values: Object.fromEntries(S.names.map((n, i) => [n, m.values[i]])) }); $(".tb-saved").textContent = "Sent to the list of runs, below."; }
    else if (m.type === "loading") say(`Computing the saved run again… ${(100 * m.share).toFixed(0)} %`);
    else if (m.type === "loaded") { say(S.still || ""); S.powered = true; const same = m.hash === S.opening.state_hash; $(".tb-saved").textContent = same ? `Saved run opened: ${S.opening.name}. Computed again here with the same final state, bit by bit.` : `Saved run opened: ${S.opening.name}. Its final state is NOT the same: it was made with another version of the engine.`; root.dataset.loaded = same ? "same" : "different"; play(false); }
    else if (m.type === "error") { S.error = m.message; root.dataset.error = m.message; say(`The engine could not run: ${m.message}`); }
  }
  S.setup = () => S.applied || (S.applied = controls.setup());
  const applied = controls.applied; controls.applied = () => { S.applied = controls.setup(); applied(); checkBoard(); };
  function open(load) {                                         // a saved run: its set-up, and its commands computed again
    S.opened = S.lastLoad = load.id; S.opening = load; root.dataset.loaded = ""; timeline.clear(); controls.open(load.setup); S.applied = controls.setup(); checkBoard(); S.overview = null; S.phase = -1; S.review = false;
    send("load", { config: configBytes(base, data.fields, S.applied, data.tables), commands: load.commands, periods: load.periods });
  }

  // ---------------------------------------------------------------- values as text, always there
  const kwh = (j) => `${fixed(j / 3600, 1)} Wh`;
  function values(v) {
    const three = `${fixed(v.i_a, 0)} / ${fixed(v.i_b, 0)} / ${fixed(v.i_c, 0)} A`;
    const rows = [["Time", clock(Math.round(v.t * 1e4) / 1e4)], ["Speed", `${fixed(v.omega, 1)} rad/s`], ["Reference", S.setup().control === "torque" ? `${fixed(v.reference, 1)} N·m` : `${fixed(v.reference, 1)} rad/s`], ["Shaft torque (rigid, derived)", `${fixed(v.torque_shaft, 1)} N·m`], ["Load torque", `${fixed(v.load, 1)} N·m`], ["Phase currents a / b / c", three], ["Bus voltage", `${fixed(v.v_dc, 1)} V`], ["Winding (uncalibrated)", `${fixed(v.t_winding, 1)} °C`], ["Housing (uncalibrated)", `${fixed(v.t_housing, 1)} °C`], ["Resistor (assumed)", `${fixed(v.t_resistor, 1)} °C`],
      ["Energy from the source", kwh(v.e_source)], ["Returned by braking", kwh(v.e_returned)], ["Burnt in the resistor", kwh(v.e_resistor)], ["Active trip", trips(v.trips).join(", ") || "none"], ["Fault injected", v.fault ? data.faults.find((f) => f.code === v.fault).name : "none"], ["Turns", fixed(v.turns, 1)]];
    const list = $(".tb-values");
    if (list.children.length !== rows.length) list.replaceChildren(...rows.map(() => { const d = document.createElement("div"); d.append(document.createElement("dt"), document.createElement("dd")); return d; }));
    rows.forEach(([k, x], i) => { const d = list.children[i]; if (d.children[0].textContent !== k) d.children[0].textContent = k; if (d.children[1].textContent !== x) d.children[1].textContent = x; });
    const state = $(".tb-state"), title = PHASE_TEXT[v.phase], lost = v.topology > 1 && v.phase >= 3 && v.phase <= 5 && (v.trips & data.link_loss), hint = lost ? "The link was lost: the C2000 brought the motor down by itself." : v.phase === 5 ? `${HINT[5]} Cause: ${trips(v.first_trip || v.trips).join(", ")}.` : v.phase === 2 && v.align_reason ? `The angle was not found: ${data.align_reasons[v.align_reason]}. The output is open; Run tries again.` : HINT[v.phase];
    if (state.children[0].textContent !== title) state.children[0].textContent = title; if (state.children[1].textContent !== hint) state.children[1].textContent = hint;
    root.dataset.values = JSON.stringify({ k: v.k, phase: v.phase, omega: v.omega, turns: v.turns, rows: Object.fromEntries(rows), screens: S.screens ? S.screens.shown : null, angle: S.world ? S.world.angle() : null, card: $(".tb-card").hidden ? "" : $(".tb-card-body").innerText });
    if (S.review) $(".tb-where").textContent = `Shown: ${clock(v.t)} of ${clock(S.frame.live_k * 1e-4)}`;
  }

  // ---------------------------------------------------------------- one frame
  function ask(now) {
    if (!S.ready || S.waiting) return;
    S.waiting = true; const all = now - S.lastOverview > 500; if (all) S.lastOverview = now;
    send("frame", { scope_s: S.rate > 0 && S.rate < 1 ? 0.04 : 0.1, samples: 400, columns: all ? 500 : 0 });
  }
  function texts(now) { S.lastText = now; values(S.v); cards.draw(S.v, !S.playing); pace(); }
  function loop(now = performance.now()) {
    S.raf = 0;
    if (S.dead || !root.isConnected) return;
    S.raf = requestAnimationFrame(loop);
    ask(now);
    const v = S.v, dt = Math.min(0.1, Math.max(0, (now - S.lastPaint) / 1000)); S.lastPaint = now;
    if (!v) return;
    const slow = !S.playing || (S.rate > 0 && S.rate < 1);
    if (slow) S.turns = v.turns; else if (!reduced) S.turns += (v.omega / 40) * dt * 0.35;   // from 1× on a slower turn is shown, and the scene says so
    const visible = S.world && $(".tb-gl").offsetParent !== null, text = now - S.lastText > 90;
    if (visible && now - S.lastScene >= S.every) { S.lastScene = now; S.world.apply(v, { turns: S.turns, blur: slow || reduced ? 0 : Math.min(0.32, Math.abs(v.omega) / 700), guard: S.look.guard, xray: S.look.xray, linkLost: v.topology > 1 && !(v.link_up > 0.5) }); if (text || S.every) S.screens.draw(v, S.frame.scope, S.overview); S.world.render(); speed(now); }
    if (text) texts(now);
  }
  // without a graphics card a picture can take a second: the numbers and the controls do not wait for it
  const clockwork = setInterval(() => { const now = performance.now(); if (S.dead || now - S.lastPaint < 150) return; ask(now); if (S.v && !(S.world && !S.playing) && now - S.lastText > 90) texts(now); }, 100);
  function speed(now) {                                         // below 30 frames per second for 3 s, the low quality comes by itself
    const f = S.fps; f.n++; if (!f.t) { f.t = now; f.n = 0; return; }
    if (now - f.t < 1000) return;
    const fps = (1000 * f.n) / (now - f.t); root.dataset.fps = fps.toFixed(1); f.t = now; f.n = 0; f.low = fps < 30 ? f.low + 1 : 0;
    if (S.world.isLow() && f.low >= 3 && S.quality === "auto") S.world.coarse();
    if (S.quality === "auto" && f.low >= 3 && !S.world.isLow()) { S.world.quality(true); $("[data-quality] option").textContent = "Automatic (now low)"; }
  }
  async function start3d() {
    const canvas = $(".tb-gl"); let gl = null; try { gl = document.createElement("canvas").getContext("webgl2"); } catch { /* no WebGL */ }
    const still = (why) => { S.still = why; canvas.hidden = true; const i = $(".tb-still"); i.hidden = false; if (data.still) i.src = data.still; for (const b of root.querySelectorAll("[data-view], [data-do=xray], [data-do=guard], [data-quality]")) b.disabled = true; root.dataset.mode = "still"; root.dataset.ready = "1"; say(why); };
    if (!gl || !data.three) return still("This browser cannot show the 3D scene. The bench works the same: its controls and values are here.");
    const named = gl.getExtension("WEBGL_debug_renderer_info"), gpu = String(named ? gl.getParameter(named.UNMASKED_RENDERER_WEBGL) : ""), software = /SwiftShader|llvmpipe|softpipe|Basic Render|Software/i.test(gpu);   // NVIDIA on OpenGL loses objects in some frames with the smoothing of the browser (S-31): there it is drawn at twice the size
    const lose = gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext();
    try {
      say("Loading the 3D models…");
      const T = await import(new URL(data.three, document.baseURI).href), w = await buildWorld(T, canvas, $(".tb-stage"), data, (n, all) => say(`Loading the 3D models… ${n} of ${all}`), reduced, software, insets, /NVIDIA/i.test(gpu) && /OpenGL/i.test(gpu));
      if (S.dead) return w.dispose();
      S.screens = createScreens(w, trips); S.world = w; w.choose(S.board, true); S.every = software ? 200 : 0;          // no graphics card: low quality and five pictures per second from the start
      if (software) { w.quality(true); w.coarse(); $("[data-quality] option").textContent = "Automatic (now low)"; }
      root.dataset.mode = "3d"; root.dataset.gpu = w.info(); controls.pressed("view", "bench");
      let down = null; canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
      canvas.addEventListener("pointerup", (e) => { if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return; press(w.pick(e)); });
      say(w.missing.length ? `Models missing: ${w.missing.join(", ")}. The rest of the bench works.` : S.error ? `The engine could not run: ${S.error}` : ""); root.dataset.ready = "1";
    } catch (e) { still(`The 3D scene could not be loaded (${e.message}). The bench works the same.`); }
  }
  function press(id) {                                          // the pieces of the bench answer to a click, as the real ones would
    if (!id) return;
    if (BOARDS[id]) return board(id);
    if (id === "estop") act.command(S.v.phase === 6 ? "rearm" : "estop");
    else if (id === "keypad") act.command(S.v.phase === 3 ? "stop" : "run");
    if (VIEW_OF[id]) act.view(VIEW_OF[id]);
    if (cards.has(id)) cards.open(id, S.v);
  }
  $(".tb-note").textContent = data.note; $(".tb-h0").textContent = `${data.scene.heat.housing[0]} °C`; $(".tb-h1").textContent = `${data.scene.heat.housing[1]} °C`;
  root.__bench = { S, act, press, board, open, root, get world() { return S.world; } };                                  // for the browser tests

  (async () => {
    try { const wasm = await (await fetch(data.wasm)).arrayBuffer(); send("init", { wasm, config: configBytes(base, data.fields, controls.setup(), data.tables).buffer, layout: data.layout }, [wasm]); }
    catch (e) { S.error = e.message; say(`The engine could not be loaded (${e.message}).`); }
  })();
  start3d();
  return {
    update(next) { if (next.load && next.load.id !== S.lastLoad && S.ready) open(next.load); },
    dispose() { S.dead = true; clearInterval(clockwork); if (S.raf) cancelAnimationFrame(S.raf); engine.stop(); timeline.dispose(); if (S.world) S.world.dispose(); },
  };
}

export default function (component) {
  const { data, parentElement } = component, root = parentElement.querySelector(".tb");
  if (!root || !data || !data.config) return;
  if (!benches.has(root)) benches.set(root, createBench(root, component)); else benches.get(root).update(data);
  return () => setTimeout(() => { if (!root.isConnected && benches.has(root)) { benches.get(root).dispose(); benches.delete(root); } }, 500);
}
