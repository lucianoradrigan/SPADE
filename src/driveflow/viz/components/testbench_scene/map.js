// The map of the motor: the same model, cut open, painted with one quantity at a time. It paints only what the engine
// computes; a part with no value in the model is drawn as glass, so that it never covers one that has it.
import { fixed } from "./screens.js";
const HOT = ["#c2501f", "#f58a35", "#fff0dc"], COOL = ["#3b78cc", "#45b8f2", "#f2fbff"], SIDES = ["#3f9bf7", "#6b7886", "#f4685f"];   // one hue for a magnitude; two around grey for a sign
const MAPS = {
  temperature: { title: "Temperature", colors: HOT, unit: "°C", grey: "no temperature in the model", ticks: [20, 55, 90, 125, 160], marks: (q) => [["winding", q.winding], ["housing", q.housing]],
    text: "Two temperatures, those of the thermal model: winding and housing. The magnets follow the housing in the model. Uncalibrated.",
    now: (q) => `Winding ${fixed(q.winding, 1)} °C · Housing ${fixed(q.housing, 1)} °C` },
  torque: { title: "Torque", colors: SIDES, unit: "N·m/rad", grey: "gives no torque", ticks: [-50, -25, 0, 25, 50], marks: (q) => [["strongest", q.strongest]],
    text: "How much torque each place gives around the rotor, from the currents and the magnet flux: red pushes towards positive speed, blue against it. The model takes the windings as a sine: teeth and slots are not in it.",
    now: (q) => `Electromagnetic torque ${fixed(q.torque, 1)} N·m · strongest place ${fixed(q.strongest, 1)} N·m/rad` },
  pulsation: { title: "Torque pulsation", colors: COOL, unit: "N·m", grey: "no value in the model", ticks: [1, 3, 10, 30, 100], log: true, marks: (q) => (q.stator || q.rotor ? [["stator", q.stator], ["shaft", q.rotor]] : []),
    text: "How much the torque goes up and down, peak to peak in the last 0.1 s: stator, electromagnetic torque; rotor, shaft torque. It is what excites a torsional vibration, not a vibration level: vibration is not modelled.",
    now: (q) => (q.stator || q.rotor ? `Stator ${fixed(q.stator, 1)} N·m · Rotor and shaft ${fixed(q.rotor, 1)} N·m, peak to peak` : "No torque yet: power the drive on and run it to see the pulsation") },
};
const PARTS = { frame: "Housing", end_shield_de: "Housing", end_shield_nde: "Housing", fan_cowl: "Fan cowl", terminal_box: "Terminal box", stator_core: "Stator core", winding_u: "Winding", winding_v: "Winding", winding_w: "Winding", rotor_mesh: "Rotor" };

// Torque per radian of circumference at the electrical angle `phi` from the axis of the magnets: air-gap flux times current sheet.
export function torqueAt(phi, v, m) { const c = Math.cos(phi), s = Math.sin(phi); return ((3 * m.pole_pairs) / (2 * Math.PI)) * ((v.psi + m.l_d * v.i_d) * c + m.l_q * v.i_q * s) * (v.i_q * c - v.i_d * s); }
export function torqueAround(v, m, n = 360) { let sum = 0, top = 0; for (let i = 0; i < n; i++) { const t = torqueAt((2 * Math.PI * i) / n, v, m); sum += t; if (Math.abs(t) > Math.abs(top)) top = t; } return { total: (2 * Math.PI * sum) / n, strongest: top }; }

const VERTEX = "varying vec3 at; varying vec3 facing; void main() { vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; facing = mat3(modelMatrix) * normal; gl_Position = projectionMatrix * viewMatrix * w; }";
const FRAGMENT = `uniform int kind; uniform bool open_; uniform float axis, share, turn, pairs, top; uniform vec4 dq; uniform vec3 c0, c1, c2; varying vec3 at; varying vec3 facing;
vec3 ramp(float t) { t = clamp(t, 0.0, 1.0); return t < 0.5 ? mix(c0, c1, 2.0 * t) : mix(c1, c2, 2.0 * t - 1.0); }
void main() {
  if (open_ && at.z > 0.0 && at.y > axis) discard;
  vec3 n = normalize(facing), eye = normalize(cameraPosition - at); if (dot(n, eye) < 0.0) n = -n;
  float edge = pow(1.0 - abs(dot(n, eye)), 2.5), key = max(dot(n, normalize(vec3(0.25, 0.85, 0.65))), 0.0), side = max(dot(n, normalize(vec3(0.9, 0.1, 0.3))), 0.0);
  if (kind == 0) { gl_FragColor = vec4(mix(vec3(0.42, 0.50, 0.60), vec3(0.72, 0.80, 0.90), edge), 0.05 + 0.30 * edge); return; }
  float s = share;
  if (kind == 2) { float f = pairs * (atan(at.z, at.y - axis) - turn), c = cos(f), m = sin(f); s = 0.5 + 0.5 * (3.0 * pairs / 6.2831853) * (dq.x * c + dq.y * m) * (dq.w * c - dq.z * m) / top; }
  float light = 0.62 + 0.34 * key + 0.12 * side, shine = pow(max(dot(n, normalize(normalize(vec3(0.25, 0.85, 0.65)) + eye)), 0.0), 40.0);
  gl_FragColor = vec4(ramp(s) * light * (1.0 - 0.45 * edge) + 0.10 * shine, 1.0);
}`;                                                              // the light gives the shape; the colour is that of the scale beside it

export function createMap(root, data) {
  const $ = (s) => root.querySelector(s), canvas = $(".tb-map-gl"), view = $(".tb-map-view"), cfg = data.map, wave = $(".tb-map-wave"), S = { name: "temperature", q: null, on: false, shown: true, last: 0, every: 0, point: null };
  let three = null;
  const buttons = Object.entries(MAPS).map(([k, m]) => { const b = document.createElement("button"); b.type = "button"; b.dataset.map = k; b.textContent = m.title; b.addEventListener("click", () => choose(k)); return b; });
  $(".tb-map-choice").append(...buttons);
  const range = (name) => (name === "torque" ? [-cfg.torque, cfg.torque] : cfg[name]);
  function place(x, name = S.name) { const [lo, hi] = range(name); return Math.max(0, Math.min(1, MAPS[name].log ? Math.log(Math.max(x, lo) / lo) / Math.log(hi / lo) : (x - lo) / (hi - lo))); }   // from 0 to 1 along the scale
  const label = (kind, share, words) => { const e = document.createElement("span"); e.className = kind; e.style.left = `${100 * share}%`; e.textContent = words; return e; };
  function choose(name) {
    if (!MAPS[name]) return;
    S.name = name; const m = MAPS[name], bar = $(".tb-map-scale i"), last = m.ticks.length - 1; root.dataset.shownMap = name;
    for (const b of buttons) b.setAttribute("aria-pressed", String(b.dataset.map === name));
    $(".tb-map-text").textContent = m.text; $(".tb-map-grey").textContent = m.grey; bar.style.background = `linear-gradient(90deg, ${m.colors.join(", ")})`;
    bar.parentNode.replaceChildren(bar, ...m.ticks.map((t, i) => label("tb-map-tick", place(t), i === last ? `${t} ${m.unit}` : String(t)))); wave.hidden = name !== "pulsation";
    S.last = 0; S.point = null; $(".tb-map-part").textContent = ""; if (S.q) text();
  }
  function text() {
    const m = MAPS[S.name], t = m.now(S.q), e = $(".tb-map-now"), bar = $(".tb-map-scale"); if (e.textContent !== t) e.textContent = t; if (S.point) say(S.point);
    const at = m.marks(S.q).map(([w, x]) => [w, place(x)]), near = at.length === 2 && Math.abs(at[0][1] - at[1][1]) < 0.22, marks = [...bar.querySelectorAll(".tb-map-mark")];
    if (marks.length !== at.length) { for (const k of marks) k.remove(); bar.append(...at.map(([w, x]) => label("tb-map-mark", x, w))); return; }
    at.forEach(([w, x], i) => { marks[i].style.left = `${100 * x}%`; const words = near ? (x === Math.max(at[0][1], at[1][1]) && (i === 1 || at[0][1] !== at[1][1]) ? (at[0][1] <= at[1][1] ? at : [at[1], at[0]]).map((k) => k[0]).join(" · ") : "\u00a0") : w; if (marks[i].textContent !== words) marks[i].textContent = words; });
  }
  function values(v, pulse) { const t = torqueAround(v, cfg.motor), z = pulse ? pulse.size : [0, 0]; S.v = v; S.pulse = pulse; S.q = { winding: v.t_winding, housing: v.t_housing, torque: v.torque, strongest: t.strongest, around: t.total, stator: z[0], rotor: z[1] }; text(); if (!wave.hidden && S.shown) waves(); }
  function waves() {                                            // the two torques without their mean, one over the other and with the same height for a N·m
    const w = wave.clientWidth, h = wave.clientHeight, p = S.pulse; if (!w || !p) return;
    const ratio = Math.min(devicePixelRatio, 2), g = wave.getContext("2d"), lane = (h - 16) / 2, x0 = 58, wide = w - x0 - 6, top = [2, 5, 10, 25, 50, 100, 250].find((t) => 2 * t >= 1.04 * Math.max(...p.size) && t >= Math.max(...p.wave.map(Math.abs))) || 500;
    if (wave.width !== Math.round(w * ratio)) { wave.width = Math.round(w * ratio); wave.height = Math.round(h * ratio); }
    g.setTransform(ratio, 0, 0, ratio, 0, 0); g.clearRect(0, 0, w, h); g.font = "12px system-ui, sans-serif"; S.drawn = [];
    ["Stator", "Shaft"].forEach((name, k) => {
      const mid = lane * (k + 0.5), y = (r) => mid - (r / top) * (lane / 2 - 4); let lo = Infinity, hi = -Infinity;
      g.fillStyle = "#13233a"; g.fillRect(x0, lane * k + 2, wide, lane - 4); g.strokeStyle = "#40546d"; g.lineWidth = 1; g.beginPath(); g.moveTo(x0, mid); g.lineTo(x0 + wide, mid); g.stroke();
      g.fillStyle = "#e2e8f0"; g.textAlign = "left"; g.fillText(name, 0, mid - 2); g.fillStyle = "#b6c2d1"; g.fillText(`±${top}`, 0, mid + 13);
      g.strokeStyle = "#45b8f2"; g.lineWidth = 1.6; g.lineJoin = "round"; g.beginPath();
      for (let i = 0; i < 200; i++) { const a = p.wave[2 * (200 * k + i)], b = p.wave[2 * (200 * k + i) + 1], x = x0 + ((i + 0.5) / 200) * wide; lo = Math.min(lo, a); hi = Math.max(hi, b); g[i ? "lineTo" : "moveTo"](x, y(b)); g.lineTo(x, y(a)); }
      g.stroke(); S.drawn.push(hi - lo);
    });
    g.fillStyle = "#b6c2d1"; g.textAlign = "left"; g.fillText("0.1 s ago", x0, h - 2); g.textAlign = "right"; g.fillText("now · N·m around the mean", x0 + wide, h - 2);
  }

  // what each part of the model shows: 0 glass, 1 one colour with its value, 2 the torque of each place
  function paint(part, material) {
    const q = S.q, at = (x) => [1, x], magnet = /magnet/.test(material), iron = magnet || /lamination/.test(material);
    if (S.name === "temperature") return /^winding/.test(part) ? at(q.winding) : /^(frame|end_shield)/.test(part) || magnet ? at(q.housing) : [0, 0];
    if (S.name === "torque") return /^(winding|stator)/.test(part) || (part === "rotor_mesh" && iron) ? [2, 0] : [0, 0];
    return part === "rotor_mesh" ? at(q.rotor) : /^(winding|stator)/.test(part) ? at(q.stator) : [0, 0];
  }
  function build(T, motor, axis, software, doubled) {
    if (!motor || !motor.children.length) return;
    const renderer = new T.WebGLRenderer({ canvas, antialias: !software && !doubled, alpha: true }), scene = new T.Scene(), cam = new T.PerspectiveCamera(24, 1, 0.05, 10), g = motor.clone(true), meshes = [];
    g.position.set(0, 0, 0); scene.add(g);
    g.traverse((o) => {
      if (!o.isMesh) return;
      let n = o; while (n && !PARTS[n.name]) n = n.parent;
      const part = n ? n.name : "", name = o.material.name;
      o.material = new T.ShaderMaterial({ vertexShader: VERTEX, fragmentShader: FRAGMENT, side: T.DoubleSide, uniforms: { kind: { value: 0 }, open_: { value: part !== "rotor_mesh" }, axis: { value: axis }, share: { value: 0 }, turn: { value: 0 }, pairs: { value: cfg.motor.pole_pairs }, top: { value: cfg.torque }, dq: { value: new T.Vector4() }, c0: { value: new T.Vector3() }, c1: { value: new T.Vector3() }, c2: { value: new T.Vector3() } } });
      o.castShadow = o.receiveShadow = false; meshes.push({ o, part, name });
    });
    const box = new T.Box3().setFromObject(g), reach = box.getSize(new T.Vector3()).length() / 2, middle = box.getCenter(new T.Vector3()).add(new T.Vector3(0, -0.07 * reach, 0)), rotor = g.getObjectByName("rotor"), ray = new T.Raycaster();
    const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
    function size() { const r = view.getBoundingClientRect(); if (!r.width || !r.height) return; renderer.setPixelRatio(software ? 0.75 : doubled ? 2 : Math.min(devicePixelRatio, 2)); renderer.setSize(r.width, r.height, false); cam.aspect = r.width / r.height; const d = (0.7 * reach) / Math.tan((cam.fov * Math.PI) / 360) / Math.min(1, cam.aspect); cam.position.set(0.62, 0.50, 0.80).normalize().multiplyScalar(d).add(middle); cam.lookAt(middle); cam.updateProjectionMatrix(); S.last = 0; }
    function render(angle) {
      const v = S.v, m = cfg.motor, colors = MAPS[S.name].colors.map(rgb); if (rotor) rotor.rotation.x = angle;
      for (const { o, part, name } of meshes) { const u = o.material.uniforms, [kind, share] = paint(part, name); u.kind.value = kind; u.share.value = place(share); if (o.material.transparent !== !kind) { o.material.transparent = !kind; o.material.depthWrite = Boolean(kind); o.renderOrder = kind ? 0 : 1; } u.turn.value = angle; u.dq.value.set(v.psi + m.l_d * v.i_d, m.l_q * v.i_q, v.i_d, v.i_q); u.c0.value.set(...colors[0]); u.c1.value.set(...colors[1]); u.c2.value.set(...colors[2]); }
      renderer.render(scene, cam);
    }
    function pick(e) {                                           // the part under the pointer, without the quarter that was cut away
      const r = canvas.getBoundingClientRect(); ray.setFromCamera(new T.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), cam);
      const hit = ray.intersectObject(g, true).find((h) => { const p = h.point, x = meshes.find((k) => k.o === h.object); return x && (x.part === "rotor_mesh" || !(p.z > 0 && p.y > axis)); });
      if (!hit) return null;
      const x = meshes.find((k) => k.o === hit.object); return { ...x, angle: Math.atan2(hit.point.z, hit.point.y - axis) };
    }
    const seen = new ResizeObserver(size), near = new IntersectionObserver((l) => { S.shown = l[l.length - 1].isIntersecting; }); seen.observe(view); near.observe(view); size();
    canvas.addEventListener("pointermove", (e) => { S.point = pick(e); say(S.point); }); canvas.addEventListener("pointerleave", () => { S.point = null; say(null); });
    S.every = software ? 500 : 0; S.on = true;
    three = { render, pick, memory: () => ({ ...renderer.info.memory }), dispose() { seen.disconnect(); near.disconnect(); for (const { o } of meshes) o.material.dispose(); renderer.dispose(); renderer.forceContextLoss(); } };
  }
  function say(p) {
    const e = $(".tb-map-part"), m = MAPS[S.name]; if (!p || !S.q) { e.textContent = ""; return; }
    const [kind, share] = paint(p.part, p.name), x = kind === 2 ? torqueAt(cfg.motor.pole_pairs * (p.angle - S.angle), S.v, cfg.motor) : share;
    e.textContent = `${/magnet/.test(p.name) ? "Magnets" : PARTS[p.part] || "Part"}: ${kind ? `${fixed(x, 1)} ${m.unit}` : m.grey}`;
  }
  function still() { canvas.hidden = true; $(".tb-map-none").hidden = false; }
  choose("temperature");
  return { choose, values, build, still, name: () => S.name, now: () => S.q, place, drawn: () => S.drawn, colors: () => Object.fromEntries(Object.entries(MAPS).map(([k, m]) => [k, m.colors])), memory: () => (three ? three.memory() : null), names: () => Object.keys(MAPS),
    draw(now, angle) { if (!three || !S.q || !S.shown || now - S.last < S.every) return; S.last = now; S.angle = angle; three.render(angle); },
    dispose() { if (three) three.dispose(); three = null; } };
}
