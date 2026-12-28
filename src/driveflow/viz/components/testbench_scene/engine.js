// The engine of the test bench: testbench.wasm, the same C files that Python compiles. `makeHost` uses nothing from
// outside itself because its text is also the source of the Web Worker. It answers messages; it draws nothing.
export function makeHost(post) {
  const PERIOD = 1e-4, HISTORY = 2048;
  let x = null, memory = null, sim = 0, shared = 0, names = [], signals = [], events = [], layout = null;
  const S = { running: false, rate: 1, review: false, until: -1, debt: 0, last: 0, budget: 14, top: 0, chunk: 400, sent: 0, achieved: 0, meterT: 0, meterK: 0, busy: false, onMain: false };
  const now = () => performance.now();
  const at = (what) => x.tb_at(sim, what), count = (what) => x.tb_count(sim, what);
  const text = (p) => { const u = new Uint8Array(memory.buffer); let s = "", c; while ((c = u[p++])) s += String.fromCharCode(c); return s.trim().split(" "); };
  const k = () => count(S.review ? 8 : 7);

  async function init(m) {
    const { instance } = await WebAssembly.instantiate(m.wasm, {});   // bytes, not streaming: it does not depend on the MIME type
    x = instance.exports; memory = x.memory; sim = x.tb_instance(); shared = x.tb_shared(); layout = m.layout; S.onMain = Boolean(m.onMain);
    if (S.onMain) { S.budget = 6; S.top = 10; }
    names = text(x.tb_names(0)); signals = text(x.tb_names(1)); events = text(x.tb_names(2));
    const want = { 1: layout.config, 6: layout.seed, 7: layout.segment, 8: layout.ctrl, 9: layout.det, 10: layout.net, 14: layout.signals, 15: layout.abi };
    for (const [i, v] of Object.entries(want)) if (x.tb_sizeof(Number(i)) !== v) throw new Error(`the engine and the page do not match (${i}: ${x.tb_sizeof(Number(i))}, ${v})`);
    reset(m.config);
    post({ type: "ready", names, signals, events });
    S.last = now(); pump();
  }
  function reset(config) {
    new Uint8Array(memory.buffer).set(new Uint8Array(config), at(0));
    x.tb_start(sim);
    Object.assign(S, { running: false, review: false, until: -1, debt: 0, sent: 0, achieved: 0, meterT: now(), meterK: 0 });
  }
  const advance = (n) => { if (S.review) x.tb_review(sim, n); else x.tb_run(sim, n); };

  // ---------------------------------------------------------------- time
  const channel = new MessageChannel(); channel.port1.onmessage = () => tick();
  function pump(soon) { if (S.busy) return; S.busy = true; if (soon) channel.port2.postMessage(0); else setTimeout(tick, 4); }
  function tick() {
    S.busy = false;
    const t = now(), dt = Math.min(0.1, (t - S.last) / 1000);
    S.last = t;
    let behind = false;
    if (S.running) {
      const fastest = S.rate === 0, rate = S.top ? Math.min(S.rate || S.top, S.top) : S.rate;
      let left = fastest && !S.top ? 1e9 : dt * rate / PERIOD + S.debt;
      const whole = Math.floor(left);
      S.debt = left - whole; left = whole;
      if (S.until >= 0) left = Math.min(left, S.until - k());
      const end = now() + S.budget;
      while (left > 0 && now() < end) { const n = Math.min(left, S.chunk); advance(n); left -= n; S.meterK += n; }
      behind = left > 0;
      if (behind) S.debt = 0;                                   // it cannot keep up: the achieved speed is shown, nothing is skipped
      if ((S.until >= 0 && k() >= S.until) || (S.review && k() >= count(7))) { S.running = false; post({ type: "paused", k: k() }); }
    }
    if (t - S.meterT >= 500) { S.achieved = (S.meterK * PERIOD) / ((t - S.meterT) / 1000); S.meterT = t; S.meterK = 0; }
    pump(behind);
  }

  // ---------------------------------------------------------------- what the page asks for
  function values() { const n = x.tb_read(sim, S.review ? 1 : 0, shared); return new Float64Array(memory.buffer, shared, n).slice(); }
  function newEvents() {
    const n = count(2), v = new DataView(memory.buffer), p = at(4), out = [];
    for (let i = S.sent; i < n; i++) { const e = p + 32 * i; out.push({ t_s: v.getFloat64(e, true), a: v.getFloat64(e + 8, true), b: v.getFloat64(e + 16, true), event: events[v.getInt32(e + 24, true) - 1] }); }
    S.sent = n;
    return out;
  }
  function scope(seconds, want) {                               // the last samples of the four signals the oscilloscope draws
    const ring = new Float32Array(memory.buffer, at(S.review ? 2 : 1), HISTORY * signals.length), end = k();
    const n = Math.min(Math.round(seconds / PERIOD), HISTORY, end), step = Math.max(1, Math.floor(n / want)), m = Math.floor(n / step), cols = ["i_a", "i_b", "i_c", "omega"].map((s) => signals.indexOf(s)), out = new Float32Array(4 * m);
    for (let i = 0; i < m; i++) { const row = ((end - 1 - (m - 1 - i) * step) & (HISTORY - 1)) * signals.length; for (let c = 0; c < 4; c++) out[4 * i + c] = ring[row + cols[c]]; }
    return { samples: out, n: m, step_s: step * PERIOD };
  }
  function pulse() {                                            // the two torques in the last 0.1 s without their straight trend: peak to peak, and the lowest and highest of each of 200 stretches
    const ring = new Float32Array(memory.buffer, at(S.review ? 2 : 1), HISTORY * signals.length), end = k(), n = Math.min(1000, end);
    const wave = new Float32Array(2 * 2 * 200), size = ["torque", "torque_shaft"].map((name, w) => {
      if (n < 400) return 0;
      const c = signals.indexOf(name), y = (i) => ring[((end - n + i) & (HISTORY - 1)) * signals.length + c], mid = (n - 1) / 2; let mean = 0, slope = 0, lo = Infinity, hi = -Infinity;
      for (let i = 0; i < n; i++) { mean += y(i) / n; slope += ((i - mid) * y(i) * 12) / (n * (n * n - 1)); }
      for (let i = 0; i < n; i++) { const r = y(i) - mean - slope * (i - mid); lo = Math.min(lo, r); hi = Math.max(hi, r); const j = 2 * (200 * w + Math.floor((200 * i) / n)), first = Math.floor((200 * i) / n) !== Math.floor((200 * (i - 1)) / n); wave[j] = first ? r : Math.min(wave[j], r); wave[j + 1] = first ? r : Math.max(wave[j + 1], r); }
      return hi - lo;
    });
    return { size, wave, seconds: n * PERIOD };
  }
  function overview(columns) {                                  // lowest, highest and mean of every signal, in at most `columns` stretches
    const bins = count(0), size = count(1), join = Math.max(1, Math.ceil(bins / columns)), n = Math.floor(bins / join), ns = signals.length, b = new Float32Array(memory.buffer, at(3), 3 * ns * bins), out = new Float32Array(3 * ns * n);
    for (let i = 0; i < n; i++) for (let s = 0; s < ns; s++) {
      let lo = Infinity, hi = -Infinity, sum = 0;
      for (let j = 0; j < join; j++) { const q = 3 * ((i * join + j) * ns + s); lo = Math.min(lo, b[q]); hi = Math.max(hi, b[q + 1]); sum += b[q + 2]; }
      const o = 3 * (i * ns + s); out[o] = lo; out[o + 1] = hi; out[o + 2] = sum / (join * size);
    }
    return { data: out, n, bin_s: join * size * PERIOD };
  }
  function commands() {
    const n = count(4), v = new DataView(memory.buffer), p = at(5), out = [];
    for (let i = 0; i < n; i++) { const c = p + 32 * i; out.push([v.getInt32(c + 24, true), v.getInt32(c + 28, true), v.getFloat64(c, true), v.getFloat64(c + 8, true), v.getFloat64(c + 16, true)]); }
    return out;
  }
  const hex = (v) => (v >>> 0).toString(16).padStart(8, "0"), hash = (r = 0) => hex(x.tb_hash(sim, r, 1)) + hex(x.tb_hash(sim, r, 0));

  const actions = {
    init,
    reset(m) { reset(m.config); },
    command(m) { S.review = false; x.tb_command(sim, m.id, m.a || 0, m.b || 0, m.c || 0); },
    play(m) { S.running = m.on; S.until = -1; S.debt = 0; S.last = S.meterT = now(); S.meterK = 0; },
    rate(m) { S.rate = m.rate; S.debt = 0; },                   // times real time; 0: as fast as this computer can
    step(m) { S.running = false; advance(m.n || 1); },
    seek(m) { S.running = false; S.review = true; S.until = -1; x.tb_seek(sim, Math.max(0, Math.min(count(7), Math.round(m.k)))); },
    zoom(m) { x.tb_seek(sim, Math.max(0, m.k - m.n)); Object.assign(S, { review: true, running: true, until: Math.min(m.k, count(7)), debt: 0 }); },
    live() { S.review = false; S.running = false; S.until = -1; },
    load(m) {                                                   // a saved run: the same commands, as fast as possible
      reset(m.config);
      for (const c of m.commands) x.tb_schedule(sim, ...c);
      let left = m.periods;
      const go = () => { const end = now() + 40; while (left > 0 && now() < end) { const n = Math.min(left, 2000); x.tb_run(sim, n); left -= n; } post({ type: "loading", share: 1 - left / m.periods }); if (left > 0) setTimeout(go, 0); else post({ type: "loaded", hash: hash(), k: count(7) }); };
      go();
    },
    frame(m) {
      const s = scope(m.scope_s || 0.04, m.samples || 400), v = values(), r = { type: "frame", v, scope: s, pulse: pulse(), events: newEvents(), k: k(), live_k: count(7), running: S.running, review: S.review, achieved: S.achieved, trend: x.tb_trend(sim, S.review ? 1 : 0) }, move = [v.buffer, s.samples.buffer];
      if (m.columns) { r.overview = overview(m.columns); move.push(r.overview.data.buffer); }
      post(r, move);
    },
    save(m) { post({ type: "saved", commands: commands(), periods: count(7), hash: hash(), overview: overview(m.columns || 500), values: values(), dropped: count(3) }); },
    state(m) { const n = x.tb_export(sim, 0, shared); post({ type: "state", bytes: new Uint8Array(memory.buffer, shared, n).slice(), hash: hash(), tag: m.tag }); },
    bench(m) { const t = now(); x.tb_run(sim, m.n); post({ type: "bench", n: m.n, ms: now() - t }); },
    destroy() { S.running = false; S.busy = true; },
  };
  return { async receive(m) { try { await actions[m.type](m); } catch (e) { post({ type: "error", message: String((e && e.message) || e) }); } } };
}

// The bytes of a configuration: those Python sent, with the choices of the person written where Python said each field is.
export function configBytes(base, fields, setup, tables) {
  const bytes = base.slice(), v = new DataView(bytes.buffer, bytes.byteOffset);
  const put = (name, value) => { const [offset, type] = fields[name]; if (type === "d") v.setFloat64(offset, value, true); else v.setInt32(offset, value, true); };
  const segments = setup.segments || [], ageing = setup.ageing || { kind: "none" };
  put("alignment", setup.alignment ? 1 : 0); put("plant.theta0", setup.alignment ? tables.initial_angle : 0); put("plant.bus", setup.bus === "one_quadrant" ? 1 : 0); put("plant.resistor", setup.resistor ? 1 : 0); put("plant.noise", setup.noise === false ? 0 : 1); put("plant.v_source", setup.source * tables.v_dc);
  put("topology", tables.topologies[setup.topology]); put("torque_control", setup.control === "torque" ? 1 : 0); put("detector", tables.detector && setup.control === "speed" ? 1 : 0); put("load_type", tables.load_types[setup.load_type]);
  put("total_s", setup.total_s); put("manual", segments.length ? 0 : 1); put("segments", segments.length);
  put("plant.age_kind", tables.ageing.indexOf(ageing.kind));
  if (ageing.kind !== "none") { put("plant.age_final", ageing.final); put("plant.age_seconds", 3600 * ageing.hours); put("plant.age_phase", ageing.phase || 0); }
  v.setBigUint64(fields.seed[0], BigInt(setup.seed), true);
  segments.forEach((g, i) => { const o = fields.segment[0] + 40 * i; v.setFloat64(o, g.s, true); v.setFloat64(o + 8, g.speed, true); v.setFloat64(o + 16, g.load, true); v.setFloat64(o + 24, g.ramp_s, true); v.setInt32(o + 32, tables.load_types[g.kind], true); v.setInt32(o + 36, 0, true); });
  return bytes;
}

// In a Web Worker, so that drawing never waits. Without one it runs here, up to 10 times real time, and the page says so.
export function startEngine(onMessage) {
  try {
    const url = URL.createObjectURL(new Blob([`const host=(${makeHost.toString()})((m,t)=>postMessage(m,t||[]));onmessage=(e)=>host.receive(e.data);`], { type: "text/javascript" })), w = new Worker(url);
    w.onmessage = (e) => onMessage(e.data);
    w.onerror = (e) => onMessage({ type: "error", message: e.message || "the worker stopped" });
    return { worker: true, send: (m, t) => w.postMessage(m, t || []), stop() { w.terminate(); URL.revokeObjectURL(url); } };
  } catch {
    const host = makeHost((m) => onMessage(m));
    return { worker: false, send: (m) => host.receive({ ...m, onMain: true }), stop() { host.receive({ type: "destroy" }); } };
  }
}
