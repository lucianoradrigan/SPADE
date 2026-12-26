// 3D scene of the Motor Twin page. It replays a stored run: the angle and every value come from `data.run`, and
// nothing is computed here except the interpolation of the angle between two stored samples. three.js (MIT) and the
// models are files of the repo, served by the app itself and fetched only when the scene is on the page. No CDN.
const PHASE = { u: "#c8452f", v: "#d9a21b", w: "#2f6fb5" };
const SHELL = ["frame", "end_shield_de", "end_shield_nde", "terminal_box", "fan_cowl"];
const HEATED = ["frame", "end_shield_de", "end_shield_nde"];
const RAMP = ["#5f7f95", "#e0a13a", "#c8321f"];            // cold, middle, at the limit
const STATE_COLOUR = { DRY_RUN: "#6fb7cc", ARMED: "#f0c35a", SAFE_BRINGUP: "#f0c35a", TRIPPED: "#ff7a66" };
const VIEWS = { all: [[0.62, 0.72, 1.75], [0.10, 0.33, 0]], motor: [[0.52, 0.42, 1.0], [-0.12, 0.17, 0.14]], drive: [[0.34, 0.60, 0.78], [0.17, 0.515, -0.1]], board: [[0.50, 0.535, 0.075], [0.455, 0.495, -0.21]] };
const rad = (d) => (d * Math.PI) / 180;
const scenes = new WeakMap();

function hasWebGL() {
  try { const c = document.createElement("canvas"); return Boolean(c.getContext("webgl2")); } catch { return false; }
}

function createScene(root) {
  const $ = (s) => root.querySelector(s);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const S = { data: null, i: 0, frac: 0, playing: false, inside: false, view: "all", last: 0, world: null, raf: 0, loading: false, dead: false };

  const run = () => S.data.run;
  const count = () => run().t_s.length;
  const say = (text) => { const m = $(".twin-msg"); m.textContent = text || ""; m.hidden = !text; };

  // ---------------------------------------------------------------- values as text: always there, with or without WebGL
  function values(i) {
    const r = run(), at = (k) => r[k][i];
    const tripped = at("tripped") > 0.5, faultOn = Boolean(S.data.fault) && at("t_s") >= S.data.fault.at_s;
    return { t_s: at("t_s"), omega_rad_s: at("omega_rad_s"), torque_nm: at("torque_nm"), i_a_a: at("i_a_a"), i_b_a: at("i_b_a"), i_c_a: at("i_c_a"), temp_winding_c: at("temp_winding_c"), v_dc_v: at("v_dc_v"), voltage_use: at("voltage_use"), state: tripped ? "TRIPPED" : S.data.state, fault: faultOn ? S.data.fault.name : "" };
  }
  function showValues() {
    const v = values(S.i), b = S.data.board_info;
    const rows = [["Time", `${(1000 * v.t_s).toFixed(1)} ms`], ["Speed", `${v.omega_rad_s.toFixed(1)} rad/s`], ["Torque", `${v.torque_nm.toFixed(1)} N·m`], ["i_a", `${v.i_a_a.toFixed(1)} A`], ["i_b", `${v.i_b_a.toFixed(1)} A`], ["i_c", `${v.i_c_a.toFixed(1)} A`],
      ["Winding (uncalibrated)", `${v.temp_winding_c.toFixed(1)} °C`], ["V_dc", `${v.v_dc_v.toFixed(0)} V`], ["Voltage used", `${(100 * v.voltage_use).toFixed(0)} %`], ["Drive state", v.state], ["Board", `${b.name}: ${b.loop}, ${b.period}`], ["Support level", b.level]];
    if (S.data.fault) rows.push(["Injected fault", v.fault || `none yet (${S.data.fault.name} at ${(1000 * S.data.fault.at_s).toFixed(0)} ms)`]);
    $(".twin-values").replaceChildren(...rows.map(([k, x]) => { const d = document.createElement("div"), a = document.createElement("dt"), c = document.createElement("dd"); a.textContent = k; c.textContent = x; d.append(a, c); return d; }));
    root.dataset.index = String(S.i);
    root.dataset.values = JSON.stringify(v);
  }
  function angle() {                                        // stored mechanical angle, linear between two samples
    const th = run().theta_m_rad, j = Math.min(S.i + 1, th.length - 1);
    return th[S.i] + S.frac * (th[j] - th[S.i]);
  }

  // ---------------------------------------------------------------- drawing
  function draw() {
    showValues();
    $(".twin-seek").value = String(S.i);
    if (S.world) { S.world.apply(); S.world.render(); }
  }
  function frame(now) {
    S.raf = 0;
    if (S.dead || !root.isConnected) return;
    const dt = Math.max(0, Math.min(0.1, (now - S.last) / 1000));  // a frame may be stamped before the click that started it
    S.last = now;
    if (S.playing) {
      const dtSample = run().t_s[1] - run().t_s[0];
      let pos = S.i + S.frac + dt / Number($(".twin-factor").value) / dtSample;
      if (pos >= count() - 1) { pos = count() - 1; play(false); }
      S.i = Math.floor(pos); S.frac = pos - S.i;
      draw();
    } else if (S.world && S.world.moving()) S.world.render();
    if (S.playing || (S.world && S.world.moving())) wake();
  }
  function wake() { if (!S.raf && !S.dead) S.raf = requestAnimationFrame(frame); }
  function play(on) {
    S.playing = on && S.world !== null;
    if (S.playing && S.i >= count() - 1) { S.i = 0; S.frac = 0; }
    $(".twin-play").textContent = S.playing ? "Pause" : "Play";
    if (S.playing) { S.last = performance.now(); wake(); }
  }
  function seek(i) { S.i = Math.max(0, Math.min(count() - 1, i)); S.frac = 0; draw(); }

  // ---------------------------------------------------------------- three.js world
  async function build() {
    const T = await import(/* @vite-ignore */ new URL(S.data.three, document.baseURI).href);
    const canvas = $(".twin-gl");
    const renderer = new T.WebGLRenderer({ antialias: true, canvas, preserveDrawingBuffer: false });
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFShadowMap;
    renderer.toneMapping = T.NeutralToneMapping; renderer.toneMappingExposure = 0.92;
    const scene = new T.Scene(); scene.background = new T.Color("#aeb6bc");
    scene.environment = new T.PMREMGenerator(renderer).fromScene(new T.RoomEnvironment(), 0.03).texture; scene.environmentIntensity = 0.55;
    const cam = new T.PerspectiveCamera(32, 1, 0.01, 20), ctl = new T.OrbitControls(cam, canvas);
    Object.assign(ctl, { minDistance: 0.18, maxDistance: 3.2, maxPolarAngle: 1.62, enableDamping: false });
    const sun = new T.DirectionalLight("#fff4e6", 2.6); sun.position.set(-0.9, 1.7, 1.5); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.002;
    Object.assign(sun.shadow.camera, { left: -1, right: 1, top: 1, bottom: -0.6, near: 0.5, far: 4.5 }); scene.add(sun);
    const rim = new T.DirectionalLight("#cfe4ff", 0.9); rim.position.set(1.6, 1.0, -0.4); scene.add(rim);
    const std = (c, r, m = 0) => new T.MeshStandardMaterial({ color: c, roughness: r, metalness: m });
    const add = (g, m, x, y, z) => { const o = new T.Mesh(g, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; scene.add(o); return o; };
    add(new T.PlaneGeometry(12, 12).rotateX(-Math.PI / 2), std("#9aa3a9", 0.9), 0, 0, 0).castShadow = false;
    add(new T.BoxGeometry(0.72, 0.62, 0.012), std("#7d868c", 0.5, 0.35), 0.30, 0.46, -0.236);
    add(new T.BoxGeometry(0.62, 0.022, 0.34), std("#525b61", 0.55, 0.5), -0.13, 0.011, 0.14);

    const loader = new T.GLTFLoader().setMeshoptDecoder(T.MeshoptDecoder), missing = [];
    const label = (text, colour) => { const c = document.createElement("canvas"); c.width = 512; c.height = 96; const g = c.getContext("2d"); g.fillStyle = "#0b1525"; g.fillRect(0, 0, 512, 96); g.strokeStyle = colour; g.lineWidth = 8; g.strokeRect(4, 4, 504, 88); g.fillStyle = "#ffffff"; g.font = "600 40px sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, 256, 50, 480); const x = new T.CanvasTexture(c); x.colorSpace = T.SRGBColorSpace; const s = new T.Sprite(new T.SpriteMaterial({ map: x, depthTest: false })); s.renderOrder = 10; return s; };
    async function load(name, box) {
      const m = S.data.scene.models[name], holder = new T.Group();
      try {
        if (!S.data.models[name]) throw new Error("no file");
        const reply = await fetch(S.data.models[name]);
        if (!reply.ok) throw new Error(`HTTP ${reply.status}`);
        const g = (await loader.parseAsync(await reply.arrayBuffer(), "")).scene;
        g.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; o.material = o.material.clone(); } });
        if (m.fit_long_side_m) {
          let b = new T.Box3().setFromObject(g); g.scale.setScalar(m.fit_long_side_m / Math.max(b.max.x - b.min.x, b.max.z - b.min.z)); g.updateMatrixWorld(true);
          b = new T.Box3().setFromObject(g); const c = b.getCenter(new T.Vector3()); g.position.set(g.position.x - c.x, 0.0016, g.position.z - c.z);
        } else g.scale.setScalar(m.scale || 1);
        holder.add(g);
      } catch (e) {
        missing.push(name);
        const o = new T.Mesh(new T.BoxGeometry(...box), std("#8a949b", 0.8)); o.position.y = box[1] / 2; holder.add(o);
        const s = label("model missing", "#f0c35a"); s.scale.set(0.16, 0.03, 1); s.position.y = box[1] + 0.03; holder.add(s);
      }
      holder.position.set(...m.position);
      if (m.rotation_deg) holder.rotation.set(...m.rotation_deg.map(rad));
      scene.add(holder);
      return holder;
    }
    const [motor, drive, board] = await Promise.all([load("motor", [0.4, 0.26, 0.22]), load("drive", [0.17, 0.33, 0.2]), load(S.data.board, [0.1, 0.01, 0.06])]);
    let boards = { [S.data.board]: board };
    scene.updateMatrixWorld(true);
    const where = (r, n, dflt) => { const o = r.getObjectByName(n); return o ? o.getWorldPosition(new T.Vector3()) : new T.Vector3(...dflt); };
    const V = (...a) => new T.Vector3(...a);

    // three phase cables from the drive to the motor, one per phase current
    const a = where(drive, "anchor_motor_cable", [0.145, 0.36, -0.06]), b = where(motor, "anchor_cable", [-0.1, 0.2, 0.25]), cables = {};
    ["u", "v", "w"].forEach((k, n) => {
      const d = (n - 1) * 0.011, pts = [a.clone().add(V(d, 0, 0)), a.clone().add(V(d, -0.05, 0)), V(0.215 + d, 0.18, -0.10), V(0.235 + d, 0.05, 0.02), V(0.232 + d, 0.006, 0.17), V(0.215 + d, 0.006, 0.315 + d), V(0.10, 0.006, 0.352 + d), V(-0.02, 0.035, 0.345 + d), V(b.x - 0.012, 0.13, 0.318 + d), V(b.x + d, b.y - 0.02, b.z + 0.052), b.clone().add(V(d, 0, 0))];
      cables[k] = add(new T.TubeGeometry(new T.CatmullRomCurve3(pts, false, "centripetal"), 140, 0.0042, 10), std("#23272a", 0.5), 0, 0, 0);
    });
    const rotorNode = S.data.scene.models.motor.rotor_node, rotor = motor.getObjectByName(rotorNode), axis = S.data.scene.models.motor.spin_axis || "x";
    // a model without a separate rotor is not cut: a pointer next to the shaft turns instead
    const spinner = rotor || (() => { const g = new T.Group(); g.position.copy(where(motor, "anchor_shaft_end", [0.12, 0.154, 0.14])); const p = new T.Mesh(new T.BoxGeometry(0.004, 0.06, 0.008), std("#c8452f", 0.4)); p.position.y = 0.03; g.add(p); scene.add(g); return g; })();
    const windings = Object.fromEntries(["u", "v", "w"].map((k) => [k, motor.getObjectByName("winding_" + k)]).filter(([, o]) => o && o.isMesh));
    const shell = [];
    for (const n of SHELL) { const p = motor.getObjectByName(n); if (p) p.traverse((o) => { if (o.isMesh) shell.push({ mesh: o, base: o.material.color.clone(), heated: HEATED.includes(n) }); }); }

    // the drive's screen
    const cv = document.createElement("canvas"); cv.width = 1024; cv.height = 576; const g2 = cv.getContext("2d"), screen = new T.CanvasTexture(cv); screen.colorSpace = T.SRGBColorSpace; screen.flipY = false; screen.anisotropy = 8;
    const display = drive.getObjectByName("display"); if (display) display.material = new T.MeshBasicMaterial({ map: screen, toneMapped: false });
    let shown = "";
    function drawScreen(v) {
      const lines = [`${v.v_dc_v.toFixed(0)} V`, `${(100 * v.voltage_use).toFixed(0)} %`, v.state], key = lines.join("|");
      if (key === shown) return; shown = key;
      g2.fillStyle = "#0b1a22"; g2.fillRect(0, 0, 1024, 576); g2.fillStyle = "#12303d"; g2.fillRect(0, 0, 1024, 84);
      g2.fillStyle = "#f0c35a"; g2.font = "600 46px sans-serif"; g2.textAlign = "left"; g2.fillText("SIMULATED", 36, 58);
      g2.fillStyle = "#6fb7cc"; g2.font = "500 44px sans-serif"; g2.fillText("DC bus", 36, 170); g2.fillText("Voltage used", 540, 170);
      g2.fillStyle = "#d8f3fb"; g2.font = "600 120px sans-serif"; g2.fillText(lines[0], 36, 290); g2.fillText(lines[1], 540, 290);
      g2.fillStyle = STATE_COLOUR[v.state] || "#d8f3fb"; g2.font = "700 110px sans-serif"; g2.fillText(lines[2], 36, 480); screen.needsUpdate = true;
    }
    const led = (n, on, colour) => { const o = drive.getObjectByName(n); if (!o || !o.isMesh) return; o.material.emissive.set(colour); o.material.emissiveIntensity = on ? 2.4 : 0; o.material.color.set(on ? colour : "#2a2d2f"); };

    // fault marker: a ring and the name of the fault next to the affected part
    let marker = null, markerKey = "";
    function mark(v) {
      const f = S.data.fault, key = v.fault ? `${f.name}|${f.part}|${f.phase}` : "";
      if (key !== markerKey) {
        if (marker) { scene.remove(marker); marker = null; }
        markerKey = key;
        if (key) {
          const spots = { phase: where(motor, "terminal_box", [-0.13, 0.27, 0.2]), rotor: where(motor, rotorNode, [-0.13, 0.154, 0.14]), shaft: where(motor, "anchor_shaft_end", [0.15, 0.154, 0.14]), drive: where(drive, "display", [0.145, 0.6, -0.02]), encoder: where(motor, "fan_cowl", [-0.33, 0.154, 0.14]) };
          marker = new T.Group(); marker.position.copy(spots[f.part] || spots.phase);
          const ring = new T.Mesh(new T.TorusGeometry(0.045, 0.005, 12, 48), new T.MeshBasicMaterial({ color: "#ff5a45", depthTest: false })); ring.renderOrder = 9; ring.name = "ring"; marker.add(ring);
          const s = label(f.name, "#ff5a45"); s.scale.set(0.26, 0.049, 1); s.position.y = 0.085; marker.add(s); scene.add(marker);
        }
      }
      if (marker) marker.getObjectByName("ring").quaternion.copy(cam.quaternion);
    }

    const warm = new T.Color(), cold = new T.Color(RAMP[0]), mid = new T.Color(RAMP[1]), hot = new T.Color(RAMP[2]), dark = new T.Color("#23272a"), copper = new T.Color("#5a4632"), hue = new T.Color();
    function apply() {
      const v = values(S.i), max = S.data.scales.current_a, [t0, t1] = S.data.scales.temp_c;
      spinner.rotation[axis] = angle();
      root.dataset.angleDeg = String((spinner.rotation[axis] * 180) / Math.PI);  // read back from the 3D object
      const x = Math.max(0, Math.min(1, (v.temp_winding_c - t0) / (t1 - t0)));
      if (x < 0.5) warm.lerpColors(cold, mid, 2 * x); else warm.lerpColors(mid, hot, 2 * x - 1);
      for (const s of shell) { s.mesh.material.color.copy(s.heated ? warm : s.base); s.mesh.material.transparent = S.inside; s.mesh.material.opacity = S.inside ? 0.14 : 1; s.mesh.material.depthWrite = !S.inside; s.mesh.castShadow = !S.inside; }
      for (const [k, i] of [["u", v.i_a_a], ["v", v.i_b_a], ["w", v.i_c_a]]) {
        const q = Math.min(1, Math.abs(i) / max); hue.set(PHASE[k]);
        cables[k].material.color.lerpColors(dark, hue, 0.25 + 0.75 * q); cables[k].material.emissive.copy(hue); cables[k].material.emissiveIntensity = 0.9 * q;
        if (windings[k]) { windings[k].material.color.lerpColors(copper, hue, q); windings[k].material.emissive.copy(hue); windings[k].material.emissiveIntensity = 0.5 * q; }
      }
      led("led_power", true, "#dfe9ee"); led("led_run", v.state !== "TRIPPED" && Math.abs(v.omega_rad_s) > 1, "#4fe08a"); led("led_fault", v.state === "TRIPPED", "#f0604c");
      drawScreen(v); mark(v);
      for (const [k, o] of Object.entries(boards)) o.visible = k === S.data.board;
    }
    async function useBoard() { if (!boards[S.data.board]) boards[S.data.board] = await load(S.data.board, [0.1, 0.01, 0.06]); }

    let tween = null;
    function go(view, now) {
      S.view = view;
      const k = Math.max(1, 1.25 / cam.aspect), t = V(...VIEWS[view][1]), p = V(...VIEWS[view][0]).sub(t).multiplyScalar(k).add(t);
      if (now || reduced) { cam.position.copy(p); ctl.target.copy(t); ctl.update(); } else tween = { p0: cam.position.clone(), t0: ctl.target.clone(), p, t, s: performance.now() };
      root.querySelectorAll("[data-view]").forEach((e) => e.setAttribute("aria-pressed", String(e.dataset.view === view)));
    }
    function render() {
      if (tween) { const q = Math.min(1, (performance.now() - tween.s) / 600), e = q * q * (3 - 2 * q); cam.position.lerpVectors(tween.p0, tween.p, e); ctl.target.lerpVectors(tween.t0, tween.t, e); if (q === 1) tween = null; ctl.update(); }
      renderer.render(scene, cam);
    }
    ctl.addEventListener("start", () => { tween = null; });
    ctl.addEventListener("change", () => { if (!tween) { if (marker) mark(values(S.i)); renderer.render(scene, cam); } });
    const size = () => { const r = $(".twin-stage").getBoundingClientRect(); if (!r.width) return; renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setSize(r.width, r.height, false); cam.aspect = r.width / r.height; cam.updateProjectionMatrix(); go(S.view, true); render(); };
    const seen = new ResizeObserver(size); seen.observe($(".twin-stage")); size();
    root.dataset.missing = missing.join(",");
    root.dataset.rotor = rotor ? "node" : "pointer";
    return { apply, render, go, useBoard, moving: () => tween !== null, missing, dispose() { seen.disconnect(); ctl.dispose(); scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); for (const m of [].concat(o.material || [])) { for (const x of Object.values(m)) if (x && x.isTexture) x.dispose(); m.dispose(); } }); renderer.dispose(); renderer.forceContextLoss(); } };
  }
  function still(reason) {
    $(".twin-gl").hidden = true; const im = $(".twin-still"); im.hidden = false; if (S.data.still) im.src = S.data.still;
    $(".twin-play").disabled = true; $(".twin-inside").disabled = true; root.querySelectorAll("[data-view]").forEach((e) => { e.disabled = true; });
    root.dataset.mode = "still"; root.dataset.ready = "1"; say(reason);
  }

  const on = (sel, ev, fn) => $(sel).addEventListener(ev, fn);
  on(".twin-play", "click", () => play(!S.playing));
  on(".twin-seek", "input", (e) => { play(false); seek(Number(e.target.value)); });
  on(".twin-factor", "change", () => { $(".twin-slow").textContent = `Slow motion 1:${$(".twin-factor").value}`; });
  on(".twin-inside", "click", () => { S.inside = !S.inside; $(".twin-inside").setAttribute("aria-pressed", String(S.inside)); draw(); });
  root.querySelectorAll("[data-view]").forEach((e) => e.addEventListener("click", () => { if (S.world) { S.world.go(e.dataset.view); wake(); } }));

  return {
    async update(data) {
      const isNew = !S.data || S.data.run_id !== data.run_id, boardChanged = S.data && S.data.board !== data.board;
      S.data = data;
      $(".twin-seek").max = String(count() - 1);
      $(".twin-slow").textContent = `Slow motion 1:${$(".twin-factor").value}`;
      $(".twin-note").textContent = data.note || "";
      $(".twin-t0").textContent = `${data.scales.temp_c[0].toFixed(0)} °C`; $(".twin-t1").textContent = `${data.scales.temp_c[1].toFixed(0)} °C`;
      if (isNew) { play(false); S.i = 0; S.frac = 0; }
      draw();
      if (S.world) { if (boardChanged) { await S.world.useBoard(); draw(); } return; }
      if (S.loading || root.dataset.mode === "still") return;
      if (!hasWebGL()) return still("This browser cannot show the 3D scene (no WebGL). The values below are the same.");
      S.loading = true;
      try {
        const w = await build();
        if (S.dead) return w.dispose();
        S.world = w; root.dataset.mode = "3d"; await w.useBoard(); draw();
        say(w.missing.length ? `Model missing: ${w.missing.join(", ")}. A plain box is shown in its place.` : reduced ? "Reduced motion is on: the scene moves only with the time control." : "");
        root.dataset.ready = "1";
      } catch (e) { still(`The 3D scene could not be loaded (${e.message}). The values below are the same.`); }
      finally { S.loading = false; }
    },
    dispose() { S.dead = true; if (S.raf) cancelAnimationFrame(S.raf); if (S.world) S.world.dispose(); S.world = null; },
  };
}

export default function (component) {
  const { data, parentElement } = component;
  const root = parentElement.querySelector(".twin-scene");
  if (!root || !data || !data.run) return;
  if (!scenes.has(root)) scenes.set(root, createScene(root));
  const s = scenes.get(root);
  s.update(data);
  return () => setTimeout(() => { if (!root.isConnected && scenes.has(root)) { scenes.get(root).dispose(); scenes.delete(root); } }, 500);
}
