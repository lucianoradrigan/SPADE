// The controls of the bench: what the person chooses, and what each choice sends to the engine. Nothing goes to Python.
export const RATES = [[0.001, "1:1000"], [0.01, "1:100"], [0.1, "1:10"], [1, "1×"], [10, "10×"], [60, "60×"], [0, "Fastest"]];
const KIND = { constant: "Constant: it always pushes the same way", opposing: "Friction: it opposes the motion", quadratic: "Fan or pump: grows with the square of the speed", table: "Torque–speed table" };

export function loadAt(kind, load, speed, m) {                    // the same as modes.load_at in Python
  if (kind === "quadratic") return Math.abs(load) * (speed / m.quadratic_base_rad_s) ** 2;
  if (kind === "table") { const n = m.table.length, p = Math.min(Math.abs(speed) / m.table_w_max_rad_s, 1) * (n - 1), k = Math.min(Math.floor(p), n - 2); return Math.abs(load) * (m.table[k] + (p - k) * (m.table[k + 1] - m.table[k])); }
  return Math.abs(load);
}
export function torqueLimit(curve, speed) { const w = Math.min(Math.abs(speed), curve[curve.length - 1][0]); let i = 1; while (i < curve.length - 1 && curve[i][0] < w) i++; const [a, x] = curve[i - 1], [b, y] = curve[i]; return x + ((w - a) / (b - a)) * (y - x); }

export function createControls(root, data, act) {
  const $ = (s) => root.querySelector(s), all = (s) => [...root.querySelectorAll(s)], modes = data.modes;
  const setup = structuredClone(data.setup), custom = structuredClone(modes.custom.segments);
  const option = (v, t) => { const o = document.createElement("option"); o.value = v; o.textContent = t; return o; };
  const field = (n) => $(`[data-set="${n}"]`), fault = (n) => $(`[data-fault="${n}"]`);
  let pending = false, phase = 0;
  field("mode").append(...Object.entries(modes).map(([k, m]) => option(k, m.title)));
  field("topology").append(...Object.entries(data.topology_text).map(([k, t]) => option(k, t)));
  field("ageing").append(...Object.entries(data.ageing).map(([k, a]) => option(k, a.title)));
  $("[data-live-kind]").append(...Object.entries(KIND).map(([k, t]) => option(k, t)));
  fault("kind").append(...data.faults.map((f, i) => option(i, f.name)));
  $(".tb-signal").append(...Object.entries(data.signals).map(([k, t]) => option(k, t)));
  $(".tb-rates").append(...RATES.map(([r, t]) => { const b = document.createElement("button"); b.type = "button"; b.dataset.rate = r; b.textContent = t; b.addEventListener("click", () => act.rate(r)); return b; }));
  $(".tb-views").append(...Object.entries(data.scene.views).map(([k, v]) => { const b = document.createElement("button"); b.type = "button"; b.dataset.view = k; b.textContent = v.title; b.addEventListener("click", () => act.view(k)); return b; }));

  // ---------------------------------------------------------------- setpoint and load, by hand
  const hand = { setpoint: 0, load: 0, kind: setup.load_type };
  const warn = () => {
    const torque = setup.control === "torque", need = loadAt(hand.kind, hand.load, hand.setpoint, data.load_machine), top = torqueLimit(data.envelope, hand.setpoint);
    $(".tb-feasible").textContent = !torque && need > top ? `At ${hand.setpoint} rad/s the motor can give at most ${top.toFixed(0)} N·m and this load needs ${need.toFixed(0)}: the speed will not hold.` : torque ? "Torque control: the speed settles where the load takes this torque. With a constant load it may keep growing until the overspeed trip." : "";
  };
  function live(name, value, send = true) {
    const e = $(`[data-live="${name}"]`), v = Math.max(Number(e.min), Math.min(Number(e.max), Number(value) || 0));
    hand[name] = v; e.value = v; $(`[data-live-n="${name}"]`).value = v; warn();
    if (send) act.command(name, v, name === "load" ? data.load_types[hand.kind] : 0);
  }
  for (const n of ["setpoint", "load"]) { $(`[data-live="${n}"]`).addEventListener("input", (e) => live(n, e.target.value)); $(`[data-live-n="${n}"]`).addEventListener("change", (e) => live(n, e.target.value)); }
  $("[data-live-kind]").addEventListener("change", (e) => { hand.kind = e.target.value; setup.load_type = hand.kind; live("load", hand.load); });

  // ---------------------------------------------------------------- set-up: it needs a new run
  function change() { if (act.fresh()) return act.restart(); pending = true; show(); }
  field("mode").addEventListener("change", (e) => { setup.mode = e.target.value; setup.total_s = modes[setup.mode].total_s; if (setup.control === "torque" && !["manual", "custom"].includes(setup.mode)) setup.control = "speed"; change(); });
  field("minutes").addEventListener("change", (e) => { setup.total_s = 60 * Math.max(0.1, Math.min(1440, Number(e.target.value) || 1)); change(); });
  for (const n of ["topology", "bus"]) field(n).addEventListener("change", (e) => { setup[n] = e.target.value; change(); });
  field("control").addEventListener("change", (e) => { setup.control = e.target.value; if (setup.control === "torque") { if (!["manual", "custom"].includes(setup.mode)) setup.mode = "manual"; hand.kind = setup.load_type = "quadratic"; $("[data-live-kind]").value = "quadratic"; } hand.setpoint = 0; change(); });
  field("resistor").addEventListener("change", (e) => { setup.resistor = e.target.checked; change(); });
  field("alignment").addEventListener("change", (e) => { setup.alignment = e.target.checked; change(); });
  field("source").addEventListener("change", (e) => { setup.source = Math.max(90, Math.min(110, Number(e.target.value) || 100)) / 100; change(); });
  field("seed").addEventListener("change", (e) => { setup.seed = Math.max(0, Math.min(2 ** 53 - 1, Math.floor(Number(e.target.value) || 0))); change(); });
  function ageing() { const k = field("ageing").value, a = data.ageing[k]; setup.ageing = k === "none" ? { kind: "none" } : { kind: k, final: Math.max(0, Math.min(a.highest, Number(field("ageing_final").value) || 0)), hours: Math.max(0.01, Math.min(24, Number(field("ageing_hours").value) || 1)), phase: 0 }; change(); }
  field("ageing").addEventListener("change", (e) => { const a = data.ageing[e.target.value]; if (a.final) { field("ageing_final").value = a.final; field("ageing_hours").value = Math.max(0.1, (setup.total_s || 3600) / 3600); } ageing(); });
  for (const n of ["ageing_final", "ageing_hours"]) field(n).addEventListener("change", ageing);

  // ---------------------------------------------------------------- the person's own segments
  const COLUMNS = [["s", "Seconds"], ["speed", "rad/s"], ["load", "N·m"], ["ramp_s", "Ramp (s)"]];
  function table() {
    const t = document.createElement("table"), head = t.insertRow();
    for (const c of ["", ...COLUMNS.map((x) => x[1]), "Load", ""]) { const h = document.createElement("th"); h.scope = "col"; h.textContent = c; head.append(h); }
    head.children[2].textContent = setup.control === "torque" ? "N·m asked" : "rad/s";
    custom.forEach((g, i) => {
      const r = t.insertRow(); r.insertCell().textContent = i + 1;
      for (const [k, label] of COLUMNS) { const e = document.createElement("input"); Object.assign(e, { type: "number", step: "any", value: g[k] }); e.setAttribute("aria-label", `Segment ${i + 1}, ${label}`); e.addEventListener("change", () => { let v = Number(e.value) || 0; if (k === "s") v = Math.max(0.01, v); if (k === "ramp_s") v = Math.max(0, v); g[k] = v; g.ramp_s = Math.min(g.ramp_s, g.s); e.value = g[k]; edited(); }); r.insertCell().append(e); }
      const s = document.createElement("select"); s.setAttribute("aria-label", `Segment ${i + 1}, kind of load`); s.append(...Object.keys(KIND).map((k) => option(k, k))); s.value = g.kind; s.addEventListener("change", () => { g.kind = s.value; edited(); }); r.insertCell().append(s);
      const b = document.createElement("button"); b.type = "button"; b.textContent = "×"; b.setAttribute("aria-label", `Remove segment ${i + 1}`); b.disabled = custom.length === 1; b.addEventListener("click", () => { custom.splice(i, 1); table(); edited(); }); r.insertCell().append(b);
    });
    $(".tb-table").replaceChildren(t); warnCustom();
  }
  function warnCustom() { const bad = setup.control === "torque" ? [] : custom.map((g, i) => [i + 1, loadAt(g.kind, g.load, g.speed, data.load_machine), torqueLimit(data.envelope, g.speed)]).filter(([, need, top]) => need > top); $(".tb-custom-warning").textContent = bad.map(([i, need, top]) => `Segment ${i} needs ${need.toFixed(0)} N·m and there are ${top.toFixed(0)}: the speed will not hold.`).join(" "); }
  function edited() { warnCustom(); if (setup.mode === "custom") change(); }
  $('[data-do="add-segment"]').addEventListener("click", () => { if (custom.length < data.max_segments) { custom.push({ ...custom[custom.length - 1], name: String(custom.length + 1) }); table(); edited(); } });

  // ---------------------------------------------------------------- faults and links
  function faultChanged() { const f = data.faults[fault("kind").value]; Object.assign(fault("severity"), { value: f.severity, min: f.min, max: f.max, disabled: f.min === f.max }); fault("phase").disabled = !f.phase; $(".tb-fault-text").textContent = f.text; }
  fault("kind").addEventListener("change", faultChanged);
  const cut = { link: false, link_rpi: false, resistor: false };
  function toggle(name) { cut[name] = !cut[name]; act.command(name, cut[name] ? 0 : 1); show(); }
  const doing = {
    power: () => act.command("power", phase === 0 ? 1 : 0), run: () => act.command("run"), stop: () => act.command("stop"), rearm: () => act.command("rearm"), estop: () => act.command("estop"),
    inject: () => { const f = data.faults[fault("kind").value], e = fault("severity"), v = Math.max(f.min, Math.min(f.max, Number(e.value) || 0)); e.value = v; act.command("fault", f.code, v, Number(fault("phase").value)); }, remove: () => act.command("fault", 0),
    link: () => toggle("link"), link_rpi: () => toggle("link_rpi"), resistor: () => toggle("resistor"), new: () => act.restart(), save: () => act.save(), play: () => act.play(), step: () => act.step(), zoom: () => act.zoom(), present: () => act.present(),
    xray: () => act.look("xray"), guard: () => act.look("guard"),
  };
  for (const b of all("[data-do]")) if (doing[b.dataset.do]) b.addEventListener("click", () => doing[b.dataset.do]());
  $("[data-quality]").addEventListener("change", (e) => act.quality(e.target.value));

  function show() {
    const m = modes[setup.mode], manual = setup.mode === "manual", torque = setup.control === "torque";
    field("mode").value = setup.mode; field("topology").value = setup.topology; field("bus").value = setup.bus; field("control").value = setup.control; field("resistor").checked = setup.resistor; field("alignment").checked = Boolean(setup.alignment); field("source").value = Math.round(100 * setup.source); field("seed").value = setup.seed; field("ageing").value = setup.ageing.kind;
    field("minutes").value = setup.total_s ? +(setup.total_s / 60).toFixed(3) : ""; $(".tb-duration").hidden = manual; $(".tb-manual").hidden = !manual; $(".tb-custom").hidden = setup.mode !== "custom"; if (setup.mode === "custom") $(".tb-custom").open = true;
    $(".tb-ageing").hidden = setup.ageing.kind === "none"; $(".tb-ageing-text").textContent = setup.ageing.kind === "none" ? "" : `${data.ageing[setup.ageing.kind].unit}. Synthetic ageing, not a life prediction.`;
    $(".tb-mode-text").textContent = `${m.text}${/^s\d/.test(setup.mode) ? " Inspired by the duty types of IEC 60034-1; nothing is certified." : ""}`;
    $(".tb-setpoint-name").textContent = torque ? "Torque setpoint (N·m)" : "Speed setpoint (rad/s)"; for (const s of ['[data-live="setpoint"]', '[data-live-n="setpoint"]']) { $(s).min = torque ? -160 : -280; $(s).max = torque ? 160 : 280; }
    $(".tb-pending").hidden = !pending;
    const two = setup.topology !== "T1", three = setup.topology === "T3", set = (n, on, a, b) => { const e = $(`[data-do="${n}"]`); e.disabled = !on; e.setAttribute("aria-pressed", String(cut[n])); e.textContent = cut[n] ? b : a; };
    set("link", two, "Cut C2000 ↔ ESP32-S3", "Restore C2000 ↔ ESP32-S3"); set("link_rpi", three, "Cut ESP32-S3 ↔ Pi 5", "Restore ESP32-S3 ↔ Pi 5"); set("resistor", setup.resistor && setup.bus === "one_quadrant", "Disconnect the resistor", "Connect the resistor");
    warn(); warnCustom();
  }
  $("[data-live-kind]").value = hand.kind; table(); faultChanged(); show();
  return {
    setup() { return { ...structuredClone(setup), segments: setup.mode === "custom" ? structuredClone(custom) : structuredClone(modes[setup.mode].segments) }; },
    applied() { pending = false; for (const n in cut) cut[n] = false; show(); if (setup.mode === "manual") { live("load", hand.load); live("setpoint", hand.setpoint); } },
    open(s) { Object.assign(setup, structuredClone(s)); delete setup.segments; if (s.mode === "custom") { custom.splice(0, custom.length, ...structuredClone(s.segments)); table(); } hand.kind = setup.load_type; $("[data-live-kind]").value = hand.kind; pending = false; show(); },
    phase(p) {                                                       // which buttons make sense now
      phase = p; const on = { run: p === 2, stop: p === 3 || p === 7, rearm: p === 5 || p === 6, estop: p !== 6 };
      for (const [k, v] of Object.entries(on)) $(`[data-do="${k}"]`).disabled = !v;
      $('[data-do="power"]').textContent = p === 0 ? "Power on" : "Power off";
    },
    pressed(name, value) { for (const b of all(`[data-${name}]`)) b.setAttribute("aria-pressed", String(b.dataset[name] === String(value))); },
    topology(t) { setup.topology = t; show(); },
    toggled(name, on) { $(`[data-do="${name}"]`).setAttribute("aria-pressed", String(on)); },
  };
}
