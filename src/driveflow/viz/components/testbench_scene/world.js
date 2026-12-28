// The bench in three dimensions. It places the models and moves them with the numbers of the engine: it computes no
// physics. three.js (MIT) and the models are files of the repository, served by the app itself.
const PHASE = { u: "#c8452f", v: "#d9a21b", w: "#2f6fb5" };
const SHELL = ["frame", "end_shield_de", "end_shield_nde", "terminal_box", "fan_cowl"];
const HEATED = ["frame", "end_shield_de", "end_shield_nde"];
const LINKS = { link_c2000_esp32: "link_up", link_esp32_rpi: "link_up_rpi" };

export async function buildWorld(T, canvas, stage, data, progress, reduced, software, insets, doubled) {
  const cfg = data.scene, V = (...a) => new T.Vector3(...a), missing = [];
  const renderer = new T.WebGLRenderer({ canvas, antialias: !software && !doubled, powerPreference: "high-performance" });
  Object.assign(renderer.shadowMap, { enabled: true, type: T.PCFShadowMap, autoUpdate: false });
  renderer.toneMapping = T.NeutralToneMapping; renderer.toneMappingExposure = 0.95;
  const scene = new T.Scene(), G = new T.Group(), sky = "#b4bcc2";
  scene.background = new T.Color(sky); scene.fog = new T.Fog(sky, 5, 11);
  const pmrem = new T.PMREMGenerator(renderer); scene.environment = pmrem.fromScene(new T.RoomEnvironment(), 0.03).texture; scene.environmentIntensity = 0.6; pmrem.dispose();
  const cam = new T.PerspectiveCamera(32, 1, 0.02, 30), ctl = new T.OrbitControls(cam, canvas);
  Object.assign(ctl, { enableDamping: !reduced, minDistance: 0.08, maxDistance: 5, maxPolarAngle: 1.56 });
  const sun = new T.DirectionalLight("#fff4e6", 2.5), rim = new T.DirectionalLight("#cfe4ff", 0.8);
  sun.position.set(-1, 2.6, 2.2); sun.target.position.set(0.4, 0.4, 0); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.003;
  Object.assign(sun.shadow.camera, { left: -1.5, right: 1.5, top: 1.4, bottom: -1.2, near: 0.5, far: 6 }); rim.position.set(2, 1.4, 0.4);
  G.position.y = cfg.table_height; scene.add(sun, sun.target, rim, G);
  const paint = (color, roughness, metalness = 0) => new T.MeshStandardMaterial({ color, roughness, metalness });
  const floor = new T.Mesh(new T.PlaneGeometry(24, 24).rotateX(-Math.PI / 2), paint("#a4acb1", 0.85)); floor.receiveShadow = true; scene.add(floor);

  // ---------------------------------------------------------------- models
  const loader = new T.GLTFLoader().setMeshoptDecoder(T.MeshoptDecoder), names = Object.keys(cfg.models), parts = {};
  let loaded = 0;
  progress(0, names.length);
  await Promise.all(names.map(async (name) => {
    let g;
    try { g = (await loader.loadAsync(data.models[name])).scene; }
    catch { missing.push(name); g = new T.Group(); }
    g.traverse((o) => { if (!o.isMesh) return; o.castShadow = o.receiveShadow = true; o.material = o.material.clone(); if (o.material.map) o.material.map.anisotropy = software ? 1 : 8; });
    parts[name] = g; progress(++loaded, names.length);
  }));
  let rest = 0;                                                 // how far from the plate a board is mounted
  const find = (model, node) => (parts[model] && parts[model].getObjectByName(node)) || null;
  for (const [name, m] of Object.entries(cfg.models)) {
    const g = parts[name];
    if (!m.anchor) { if (m.position) g.position.set(...m.position); G.add(g); continue; }
    if (m.fit_long_side_m && g.children.length) {
      let b = new T.Box3().setFromObject(g); g.scale.setScalar(m.fit_long_side_m / Math.max(b.max.x - b.min.x, b.max.z - b.min.z)); g.updateMatrixWorld(true);
      b = new T.Box3().setFromObject(g); const c = b.getCenter(V()); g.position.set(g.position.x - c.x, 0.0016, g.position.z - c.z);
    }
    const holder = new T.Group(), anchor = find("aux", m.anchor); holder.add(g); holder.rotation.x = Math.PI / 2;
    if (anchor) holder.position.copy(anchor.position); holder.position.z += 0.012; rest = holder.position.z; parts[name] = holder; G.add(holder);
  }
  for (const [id, pegs] of Object.entries(cfg.standoffs)) {      // what holds each board on the plate
    const m = paint("#b9a06a", 0.4, 0.7); for (const [x, y] of pegs) { const o = new T.Mesh(new T.CylinderGeometry(0.0022, 0.0022, 0.0135, 12).translate(0, -0.00675, 0), m); o.position.set(x, 0.0002, -y); parts[id].children[0].parent.add(o); }
  }
  scene.updateMatrixWorld(true);
  const place = (p) => { if (Array.isArray(p)) return V(...p); const [m, n] = p.at.split("."), o = find(m, n); return (o ? G.worldToLocal(o.getWorldPosition(V())) : V()).add(V(...(p.add || [0, 0, 0]))); };
  const cables = {}, tube = (points, radius) => new T.TubeGeometry(new T.CatmullRomCurve3(points, false, "centripetal"), 100, radius, 10);

  // ---------------------------------------------------------------- the boards: one in the main place, the others wait
  const BOARDS = ["c2000", "esp32s3", "rpi5"], size_of = {};
  let board = "c2000", swap = null;
  const spot = (id, chosen) => (id === chosen ? cfg.boards.main : cfg.boards[id].place);
  for (const id of BOARDS) {
    const h = parts[id], b = new T.Box3().setFromObject(h); size_of[id] = b.isEmpty() ? V(0.1, 0.06, 0.02) : b.getSize(V()); [h.position.x, h.position.y] = spot(id, board);
  }
  const route = (c, chosen) => (c.routes[chosen] || c.routes.other).map(place);
  function lay(from, to, q) {                                   // the cables end on the connectors, also while a board moves
    scene.updateMatrixWorld(true);
    for (const [name, c] of Object.entries(cfg.cables)) { if (!c.routes) continue; const a = route(c, from), b = route(c, to); cables[name].geometry.dispose(); cables[name].geometry = tube(a.map((p, i) => p.lerp(b[i], q)), c.radius); }
  }
  scene.updateMatrixWorld(true);
  for (const [name, c] of Object.entries(cfg.cables)) { const o = new T.Mesh(tube(c.points ? c.points.map(place) : route(c, board), c.radius), paint(c.color, 0.55)); o.castShadow = true; cables[name] = o; G.add(o); }
  function choose(id, at_once) {
    if (id === board && !swap) return;
    const last = swap ? swap.to : board; swap = { from: last, to: id, s: performance.now(), p: Object.fromEntries(BOARDS.map((b) => [b, parts[b].position.clone()])) }; board = id;
    if (at_once || reduced) move(1);
  }
  function move(q) {
    const e = q * q * (3 - 2 * q);
    for (const b of BOARDS) { const o = parts[b].position, p = swap.p[b], [x, y] = spot(b, swap.to), front = b === swap.to ? 0.05 : 0; o.set(p.x + (x - p.x) * e, p.y + (y - p.y) * e, rest + front * Math.sin(Math.PI * q)); }   // the one that comes passes in front
    lay(swap.from, swap.to, e); if (!low) shadow(); if (q === 1) swap = null;
  }
  const discs = cfg.couplings.map((c) => { const o = new T.Mesh(new T.CylinderGeometry(c.radius, c.radius, 0.022, 48, 1, true).rotateZ(Math.PI / 2), new T.MeshBasicMaterial({ color: "#dfe6ea", transparent: true, opacity: 0, depthWrite: false, side: T.DoubleSide })); o.position.set(c.x, cfg.shaft_height, 0); G.add(o); return o; });

  // ---------------------------------------------------------------- what moves, and what lights up
  const turning = [find("motor", "rotor"), find("shaft", "shaftline"), find("load", "load_rotor")].filter(Boolean);
  const windings = ["u", "v", "w"].map((p) => [find("motor", "winding_" + p), new T.Color(PHASE[p])]), copper = new T.Color("#5a4632");
  const shell = SHELL.map((n) => find("motor", n)).filter(Boolean), tint = [];
  for (const n of HEATED) { const o = find("motor", n); if (o) o.traverse((m) => { if (m.isMesh && /paint/.test(m.material.name)) tint.push([m.material, m.material.color.clone()]); }); }
  const element = find("aux", "resistor_element"), button = find("aux", "estop_button"), buttonZ = button ? button.position.z : 0, glass = find("shaft", "guard_glass"), guard = find("shaft", "guard_frame");
  const lamp = Object.fromEntries([["green", "aux.tower_green"], ["amber", "aux.tower_amber"], ["red", "aux.tower_red"], ["run", "drive.led_run"], ["fault", "drive.led_fault"], ["power", "drive.led_power"], ["c2000", "c2000.led_status"], ["c2000_fault", "c2000.led_fault"], ["esp32s3", "esp32s3.led_status"], ["rpi5", "rpi5.partleds"]].map(([k, p]) => [k, find(...p.split("."))]));
  if (glass) glass.traverse((o) => { if (o.isMesh) { o.castShadow = false; Object.assign(o.material, { transparent: true, opacity: 0.16, depthWrite: false }); } });
  const glow = (o, on, color, strength = 2.2) => { if (o) o.traverse((m) => { if (m.isMesh && m.material.emissive) { m.material.emissive.set(color); m.material.emissiveIntensity = on ? strength : 0; } }); };
  const warm = new T.Color("#e0a13a"), hot = new T.Color("#c8321f"), share = (x, [lo, hi]) => Math.max(0, Math.min(1, (x - lo) / (hi - lo)));
  function screen(model, node, w, h) {
    const o = find(model, node), c = document.createElement("canvas"); c.width = w; c.height = h;
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.flipY = false; t.anisotropy = software ? 1 : 8; if (software) { t.generateMipmaps = false; t.minFilter = T.LinearFilter; }
    if (o) { o.material = new T.MeshBasicMaterial({ map: t, toneMapped: false }); o.castShadow = false; }
    return { g: c.getContext("2d"), w, h, done() { t.needsUpdate = true; } };
  }

  let xray = false, frames = 0;
  // v: the numbers of the engine; look: how to show them ({ angle in turns, blur, guard, xray, selected })
  function apply(v, look) {
    const a = 2 * Math.PI * (look.turns - Math.floor(look.turns));
    for (const o of turning) o.rotation.x = a;
    for (const d of discs) d.material.opacity = look.blur;
    [v.i_a, v.i_b, v.i_c].forEach((i, k) => { const [o, c] = windings[k], q = Math.min(1, Math.abs(i) / data.limits.i_max_a); if (!o) return; o.material.color.copy(copper).lerp(c, 0.25 + 0.75 * q); o.material.emissive.copy(c); o.material.emissiveIntensity = 0.6 * q; });
    const q = Math.min(1, v.current / data.limits.i_max_a); cables.motor.material.emissive.set("#ff8a3c"); cables.motor.material.emissiveIntensity = 0.55 * q;
    const h = share(v.t_housing, cfg.heat.housing); for (const [m, c] of tint) m.color.copy(c).lerp(h < 0.5 ? warm : hot, 0.75 * h);
    const r = share(v.t_resistor, cfg.heat.resistor); glow(element, r > 0, "#ff5a1f", 2.5 * r);
    const running = v.phase === 3 || v.phase === 4, stopped = v.phase === 5 || v.phase === 6, powered = v.phase !== 0;
    glow(lamp.green, running, "#2fe07a"); glow(lamp.amber, v.phase === 1 || v.phase === 2 || v.phase === 7 || look.linkLost, "#ffb43a", 1.6); glow(lamp.red, stopped, "#ff4030");
    glow(lamp.run, running, "#4fe08a"); glow(lamp.fault, stopped, "#f0604c"); glow(lamp.power, powered, "#dfe9ee");
    glow(lamp.c2000, powered && Math.floor(v.runs_c2000 / 2500) % 2 === 0, "#ff5a45", 3); glow(lamp.c2000_fault, v.phase === 5, "#ff3020", 3); glow(lamp.esp32s3, powered && v.topology > 1 && Math.floor(v.runs_reference / 250) % 2 === 0, "#5aa0ff", 3); glow(lamp.rpi5, powered && v.topology > 2 && Math.floor(v.runs_rpi / 25) % 2 === 0, "#3fe07a", 3);
    for (const [name, key] of Object.entries(LINKS)) { const used = v.topology >= (name === "link_esp32_rpi" ? 3 : 2), up = used && v[key] > 0.5, m = cables[name].material; m.color.set(up ? cfg.cables[name].color : used ? "#5a1f1a" : "#4d555b"); m.emissive.set(cfg.cables[name].color); m.emissiveIntensity = up && powered ? 0.5 : 0; }
    if (parts.esp32s3) parts.esp32s3.visible = v.topology >= 2; if (parts.rpi5) parts.rpi5.visible = v.topology >= 3;
    cables.link_c2000_esp32.visible = v.topology >= 2; cables.link_esp32_rpi.visible = v.topology >= 3;
    if (button) button.position.z = buttonZ - (v.phase === 6 ? 0.006 : 0);
    if (glass) glass.visible = look.guard; if (guard) guard.visible = look.guard;
    if (xray !== look.xray) { xray = look.xray; for (const g of shell) g.traverse((o) => { if (o.isMesh) { Object.assign(o.material, { transparent: xray, opacity: xray ? 0.13 : 1, depthWrite: !xray }); o.castShadow = !xray; } }); shadow(); }
  }

  // ---------------------------------------------------------------- camera, quality, clicks
  let tween = null, drawn = false, view = "bench", low = false, ratio = 1, wide = 1, high = 1;
  const shadow = () => { renderer.shadowMap.needsUpdate = true; };
  function go(name, at_once) {
    view = name; drawn = false;
    let t, p, o = [0, 0];
    if (name === "board") [t, p, o] = close();
    else { const c = cfg.views[name]; t = V(...c.target); p = V(...c.camera).sub(t).multiplyScalar(Math.max(1, 1.5 / cam.aspect)).add(t); }
    if (at_once || reduced) { tween = null; cam.position.copy(p); ctl.target.copy(t); aside(o); ctl.update(); } else tween = { p0: cam.position.clone(), t0: ctl.target.clone(), o0: shift, p, t, o, s: performance.now() };
  }
  let shift = [0, 0];
  function aside(o) { shift = o; if (o[0] || o[1]) cam.setViewOffset(wide, high, o[0], o[1], wide, high); else cam.clearViewOffset(); }
  function close() {                                            // the camera of the chosen board: as near as the free part of the picture allows
    const tan = Math.tan((cam.fov * Math.PI) / 360), i = insets(), boxes = (board === "c2000" ? ["c2000"] : [board, "c2000"]).map((b) => { const [x, y] = spot(b, board), s = size_of[b]; return [x - s.x / 2, y - s.y / 2, x + s.x / 2, y + s.y / 2]; });
    const x0 = Math.min(...boxes.map((b) => b[0])) - 0.008, y0 = Math.min(...boxes.map((b) => b[1])) - 0.006, x1 = Math.max(...boxes.map((b) => b[2])) + 0.008, y1 = Math.max(...boxes.map((b) => b[3])) + (board === "c2000" ? 0.022 : 0.008);
    const side = wide - i.left - i.right > 0.3 * wide, left = side ? i.left : 0, right = side ? i.right : 0, w = wide - left - right, h = Math.max(120, high - i.top - i.bottom), scale = Math.min(w / (x1 - x0), h / (y1 - y0)), d = (1.03 * high) / (2 * scale * tan);
    const t = V((x0 + x1) / 2, (y0 + y1) / 2 + cfg.table_height, rest);
    return [t, V(0.10, 0.12, 1).normalize().multiplyScalar(d).add(t), [wide / 2 - left - w / 2, high / 2 - i.top - h / 2]];
  }
  ctl.addEventListener("start", () => { tween = null; });
  function render() {
    if (tween) { const q = Math.min(1, (performance.now() - tween.s) / 700), e = q * q * (3 - 2 * q); cam.position.lerpVectors(tween.p0, tween.p, e); ctl.target.lerpVectors(tween.t0, tween.t, e); aside([0, 1].map((k) => tween.o0[k] + (tween.o[k] - tween.o0[k]) * e)); if (q === 1) tween = null; }
    if (swap) move(Math.min(1, (performance.now() - swap.s) / 700));
    ctl.update();
    if (!low && frames++ % 30 === 0) shadow();
    renderer.render(scene, cam); drawn = true;
  }
  function size() {
    const r = stage.getBoundingClientRect(); if (!r.width || !r.height) return;
    renderer.setPixelRatio(low ? ratio : doubled ? 2 : Math.min(devicePixelRatio, 2)); renderer.setSize(r.width, r.height, false); wide = r.width; high = r.height; cam.aspect = r.width / r.height; cam.updateProjectionMatrix(); go(view, true); shadow(); render();
  }
  function coarse() { if (ratio === 1) { ratio = 0.5; size(); } }
  function quality(isLow) { low = isLow; ratio = 1; renderer.shadowMap.enabled = !low; scene.traverse((o) => { if (o.isMesh) o.material.needsUpdate = true; }); size(); }
  const ray = new T.Raycaster(), targets = [];
  const target = (id, o) => { if (!o) return; const b = new T.Box3().setFromObject(o), m = new T.Mesh(new T.BoxGeometry(...b.getSize(V()).toArray()), new T.MeshBasicMaterial({ visible: false })); m.position.copy(G.worldToLocal(b.getCenter(V()))); m.userData.id = id; G.add(m); targets.push(m); };
  scene.updateMatrixWorld(true);
  target("estop", button); target("keypad", find("drive", "keypad")); target("drive", parts.drive); target("motor", parts.motor); target("shaft", find("shaft", "torque_body")); target("torque", find("shaft", "torque_display")); target("load", parts.load);
  for (const [id, n] of [["supply", "supply"], ["resistor", "brake_resistor"], ["screen", "hmi"], ["accelerometer", "accelerometer"], ["encoder", "encoder"], ["tower", "signal_tower"]]) target(id, find("aux", n));
  for (const b of BOARDS) { target(b, parts[b]); parts[b].attach(targets[targets.length - 1]); }     // the place to click moves with its board
  function pick(e) {
    const r = canvas.getBoundingClientRect(); ray.setFromCamera(new T.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), cam);
    const small = ["estop", "keypad", "torque", "accelerometer", "encoder"], hits = ray.intersectObjects(targets, false).filter((h) => !(parts[h.object.userData.id] && !parts[h.object.userData.id].visible));
    const first = hits.find((h) => small.includes(h.object.userData.id) && h.distance < hits[0].distance + 0.12) || hits[0];   // a button wins over the box it sits on
    return first ? first.object.userData.id : null;
  }
  const seen = new ResizeObserver(size); seen.observe(stage); size();
  return {
    apply, render, go, quality, coarse, pick, screen, missing, choose, fit: () => { if (view === "board") go(view); }, moving: () => Boolean(swap || tween || !drawn),          // still moving until the new camera is on the screen: a click lands on what is drawn
   
    board: () => ({ chosen: board, view, places: Object.fromEntries(BOARDS.map((b) => [b, { visible: parts[b].visible, x: parts[b].position.x, y: parts[b].position.y, z: parts[b].position.z }])), memory: { ...renderer.info.memory } }),
    where: (id) => { const p = parts[id].getWorldPosition(V()).project(cam), r = canvas.getBoundingClientRect(); return [r.left + ((p.x + 1) / 2) * r.width, r.top + ((1 - p.y) / 2) * r.height]; },
    angle: () => (turning[0] ? turning[0].rotation.x : 0), isLow: () => low, info: () => { const g = renderer.getContext(), x = g.getExtension("WEBGL_debug_renderer_info"); return x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : ""; },
    dispose() { seen.disconnect(); ctl.dispose(); scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); for (const m of [].concat(o.material || [])) { for (const t of Object.values(m)) if (t && t.isTexture) t.dispose(); m.dispose(); } }); if (scene.environment) scene.environment.dispose(); renderer.dispose(); renderer.forceContextLoss(); },
  };
}
