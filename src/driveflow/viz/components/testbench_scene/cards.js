// What a person reads when they click a piece of the bench: the numbers of this instant, and what is assumed about them.
import { fixed } from "./screens.js";
const SAFETY = ["running", "ramping down", "tripped"];

export function createCards(root, data, trips, changed) {
  const box = root.querySelector(".tb-card"), body = box.querySelector(".tb-card-body"), S = { id: null, code: null, showCode: false, last: null };
  const el = (t, text, kids = []) => { const e = document.createElement(t); if (text !== undefined && text !== null) e.textContent = text; e.append(...kids); return e; };
  const table = (head, rows) => el("table", null, [...(head ? [el("tr", null, head.map((h) => { const x = el("th", h); x.scope = "col"; return x; }))] : []), ...rows.map((r) => el("tr", null, r.map((c, i) => { const x = el(i ? "td" : "th", c); if (!i) x.scope = "row"; return x; })))]);
  const tasks = (head, rows) => { const t = table(head, rows); t.className = "tb-tasks"; return t; };
  const deg = (x) => (((x * 180) / Math.PI) % 360 + 540) % 360 - 180;
  const sameC = "Same C sources as the board. Compiled here for this computer, not running on the board.";
  const share = (lost, sent) => `${sent - lost} arrived, ${lost} lost of ${sent}`;

  const D = data.detector, inside = (v) => Math.abs(v.meas_omega) >= D.speeds[0] && Math.abs(v.meas_omega) <= D.speeds[1];
  const detector = (v) => {
    const running = v.phase === 3 || v.phase === 4, text = !running ? "not evaluated: the drive is not running" : ["nobody watches: this topology has no board above the C2000", "not evaluated: operating point changing or settling", "learning the healthy reference of this point", "watching", "not fitted in this set-up", inside(v) ? D.low : D.speed][v.det_state];
    const out = [el("h4", "Fault detector"), el("p", data.suggestion), table(null, [["State", text], ["Score", running && v.det_state === 3 && v.score >= 0 ? `${fixed(v.score, 2)} (over 1 is unusual)` : "–"], ["Windows since Run", `${v.windows_scored}, ${v.windows_over} over 1`]])];
    if (v.det_alarm) out.push(el("p", "Unusual behaviour in three windows in a row. It stays marked until the next Run."));
    if (running && (v.det_state === 2 || v.det_state === 3) && Math.abs(v.i_q_ref) < D.weak_below) out.push(el("p", D.weak));
    out.push(el("p", `It never trips the drive. Below ${D.min_iq} A of i_q it gives false alarms on a healthy machine (AI-N88), so there it has no opinion.`));
    return out;
  };
  const board = (id, v) => { const b = data.boards[id]; return [el("h4", "About this board"), table(null, [["Support level", b.level], ["Time per step", b.timing], ["Controller", data.artifact], ["C sources", `SHA-256 ${data.core_sha256.slice(0, 12)}…`]]), el("p", b.fixed || sameC)]; };
  const CARDS = {
    c2000: (v) => ["TI C2000", [
      v.align_stage ? el("p", v.angle_known ? "The angle comes from the counter of the encoder and its index: a study, not in the firmware." : "It does not know the angle yet: a study, not in the firmware.") : "",
      tasks(["Task", "Every", "Times"], [["Field-oriented control and protections (spade_ctrl_step)", "100 µs", v.runs_ctrl], ["Accumulator of the detector", "100 µs", v.runs_c2000]]),
      el("h4", "What it measures, and the truth of the twin"),
      table(["", "Measured", "True"], [["i_a", `${fixed(v.meas_i_a, 1)} A`, `${fixed(v.i_a, 1)} A`], ["i_b", `${fixed(v.meas_i_b, 1)} A`, `${fixed(v.i_b, 1)} A`], ["i_c", `${fixed(v.meas_i_c, 1)} A`, `${fixed(v.i_c, 1)} A`], ["Electrical angle", `${fixed(deg(v.theta_used), 1)}°`, `${fixed(deg(v.theta_e), 1)}°`], ["Speed", `${fixed(v.meas_omega, 2)} rad/s`, `${fixed(v.omega, 2)} rad/s`], ["Bus", `${fixed(v.meas_v_dc, 1)} V`, `${fixed(v.v_dc, 1)} V`], ["Winding", `${fixed(v.meas_temp, 1)} °C`, `${fixed(v.t_winding, 1)} °C`]]),
      el("h4", "What it decides"),
      table(null, [["Duties a, b, c", [v.duty_a, v.duty_b, v.duty_c].map((x) => fixed(x, 3)).join(", ")], ["Output", v.gates ? "on" : "open"], ["i_d: reference, actual", `${fixed(v.i_d_ref, 1)}, ${fixed(v.i_d, 1)} A`], ["i_q: reference, actual", `${fixed(v.i_q_ref, 1)}, ${fixed(v.i_q, 1)} A`], ["Protections", SAFETY[v.safety_state] || "–"], ["Lights", !v.phase ? "all off" : v.phase === 5 ? "status blinks with the loop; fault on" : "status blinks with the loop; fault off"], ["Active trip", trips(v.trips).join(", ") || "none"]]),
      ...(v.topology > 1 ? [el("h4", "Link with the ESP32-S3"), table(null, [["State", v.link_up ? "connected" : "CUT"], ["Windows sent", share(v.up_lost, v.up_sent)], ["Age of the last reference", v.reference_age > 1e6 ? "–" : `${fixed(v.reference_age / 10, 1)} ms`], ["Frames rejected by their check", v.rejected]])] : []),
      ...board("c2000", v)]],
    esp32s3: (v) => ["ESP32-S3", [
      tasks(["Task", "Every", "Times"], [["Ramp of the reference", "1 ms", v.runs_reference], ["Detector network (spade_dnet)", "100 ms", v.runs_detector]]),
      el("h4", "Messages"), table(null, [["Lights", v.phase ? "status blinks with the ramp" : "off"], ["Reference it sends", `${fixed(v.esp_reference, 1)} rad/s`], ["To the C2000", share(v.down_lost, v.down_sent)], ["From the C2000", share(v.up_lost, v.up_sent)], ...(v.topology > 2 ? [["Age of the order of the Pi 5", `${fixed(v.rpi_age_ms, 0)} ms`]] : [])]),
      ...detector(v), ...board("esp32s3", v)]],
    rpi5: (v) => ["Raspberry Pi 5", [
      tasks(["Task", "Every", "Times"], [["Trajectory with limited jerk", "10 ms", v.runs_rpi], ["Trend and record of the state", "100 ms", Math.floor(v.runs_rpi / 10)]]),
      table(null, [["Speed it asks for", `${fixed(v.rpi_reference, 1)} rad/s`], ["Order sent", share(v.rpi_lost, v.rpi_sent)], ["Link", v.link_up_rpi ? "connected" : "CUT"], ["Lights", v.phase ? "activity blinks with the trajectory" : "off"], ["Trend of the winding, last minute", `${fixed(60 * v.trend, 2)} °C/min, uncalibrated`]]),
      ...board("rpi5", v)]],
    motor: (v) => ["Motor", [table(null, [["Kind", "Permanent magnet synchronous, 3 pole pairs"], ["Speed", `${fixed(v.omega, 1)} rad/s`], ["Electromagnetic torque", `${fixed(v.torque, 1)} N·m`], ["Current amplitude", `${fixed(v.current, 1)} A`], ["Winding", `${fixed(v.t_winding, 1)} °C, uncalibrated`], ["Housing", `${fixed(v.t_housing, 1)} °C, uncalibrated`], ["Copper losses so far", `${fixed(v.e_copper / 3600, 1)} Wh`]]), el("p", data.motor_note)]],
    shaft: (v) => ["Shaft and torque meter", [table(null, [["Torque shown", `${fixed(v.torque_meter, 1)} N·m, filtered`], ["Torque in the shaft", `${fixed(v.torque_shaft, 1)} N·m`], ["Electromagnetic torque", `${fixed(v.torque, 1)} N·m`]]), el("p", "Rigid shaft, derived: the load plus what accelerates its inertia. It is not the electromagnetic torque.")]],
    load: (v) => ["Load machine", [table(null, [["Load torque", `${fixed(v.load, 1)} N·m`], ["Kind", ["constant: it always pushes the same way", "friction: it opposes the motion", "fan or pump", "torque–speed table"][v.load_type]], ["Holding brake", v.braked ? "closed" : "open"], ["Energy taken so far", `${fixed(v.e_load / 3600, 1)} Wh`]]), el("p", "Ideal: it gives the torque asked for at once. The holding brake (200 N·m, assumed) closes when the output is open and the load pushes.")]],
    drive: (v) => ["Drive", [table(null, [["State", ["off", "charging the bus", "ready", "running", "stopping", "tripped", "emergency stop"][v.phase]], ["Reference", `${fixed(v.reference, 1)} rad/s`], ["Bus", `${fixed(v.v_dc, 1)} V`], ["Active trip", trips(v.trips).join(", ") || "none"], ["First cause", trips(v.first_trip).join(", ") || "none"]]), el("p", "Averaged inverter with dead time: no switching ripple is modelled. Its keypad starts and stops the bench.")]],
    supply: (v) => ["Supply", [table(null, [["Bus", `${fixed(v.v_dc, 1)} V`], ["Current to the drive", `${fixed(v.source_a, 1)} A`], ["Energy delivered", `${fixed(v.e_source / 3600, 1)} Wh`], ["Energy the drive returned", `${fixed(v.e_returned / 3600, 2)} Wh`]]), el("p", v.bus_kind === "stiff" ? "Ideal supply: it absorbs the braking energy." : "A 5 mF capacitor (assumed) and a source that absorbs nothing: braking raises the voltage.")]],
    resistor: (v) => ["Braking resistor", [table(null, [["State", v.resistor_enabled ? (v.resistor_on ? "burning" : "waiting") : "disconnected"], ["Temperature", `${fixed(v.t_resistor, 1)} °C`], ["Energy burnt", `${fixed(v.e_resistor / 3600, 2)} Wh`]]), el("p", data.resistor_note)]],
    encoder: (v) => ["Encoder", [table(null, [["Electrical angle", `${fixed(deg(v.meas_theta), 2)}°`], ["True angle", `${fixed(deg(v.theta_e), 2)}°`]]), el("p", "16,384 counts per turn, assumed. Absolute angle assumed; the firmware has no alignment yet.")]],
    accelerometer: () => ["Accelerometer", [el("p", "Not modelled. The twin has no vibration, so this sensor has no signal here.")]],
    tower: (v) => ["Signal tower", [table(null, [["Green", "running or stopping"], ["Amber", "charging, ready, or a link lost"], ["Red", "tripped or emergency stop"]])]],
    screen: (v) => ["Screen", [el("p", "Phase currents of the last instants, and the whole run in four trends."), table(null, [["Speed", `${fixed(v.omega, 1)} rad/s`], ["Winding", `${fixed(v.t_winding, 1)} °C, uncalibrated`]])]],
    estop: (v) => ["Emergency stop", [el("p", v.phase === 6 ? "Pressed. The output is open. Rearm releases it; the motor starts again only with Run." : "It opens the output in the next period of 100 µs. The motor coasts.")]],
  };
  CARDS.torque = CARDS.shaft; CARDS.keypad = CARDS.drive;

  async function code(v) {
    if (!S.code) { S.code = "loading"; try { S.code = await (await fetch(data.code.url)).text(); } catch { S.code = null; return el("p", "The source file could not be read."); } }
    if (S.code === "loading") return el("p", "Reading the source…");
    if (v.phase !== 3 && v.phase !== 4) return el("p", "The controller runs from Run to the end of the stop. Now it is not running.");
    const slow = v.ctrl_count === 1 && !(data.torque_control() && v.phase === 3), name = slow ? "speed_loop" : "current_loop", [from, to] = data.code.regions[name], pre = el("pre"), lines = S.code.split("\n");
    pre.append(lines.slice(0, from - 1).join("\n") + "\n", el("mark", lines.slice(from - 1, to).join("\n")), lines.slice(to).join("\n")); pre.tabIndex = 0; pre.setAttribute("aria-label", "spade_ctrl.c");
    const out = el("div", null, [el("p", `spade_ctrl.c, period ${Math.round(v.k)}: ${slow ? "speed loop, one period of every ${data.code.speed_divider}, and then the current loop" : "current loop, every period"}.`), pre]);
    requestAnimationFrame(() => { const m = pre.querySelector("mark"); if (m) pre.scrollTop = m.offsetTop - pre.offsetTop - 30; });
    return out;
  }
  async function draw(v, full) {
    if (!S.id || !v) return;
    S.last = v;
    const [title, parts] = CARDS[S.id](v);
    box.querySelector("h3").textContent = title;
    const keep = body.querySelector(".tb-code"), holder = el("div"); holder.append(...parts);
    if (body.firstChild) body.firstChild.replaceWith(holder); else body.append(holder);
    if (S.id === "c2000" && !keep) {
      const d = el("div"); d.className = "tb-code"; const b = el("button", "Show the code running"); b.type = "button"; b.setAttribute("aria-expanded", "false");
      b.addEventListener("click", async () => { S.showCode = !S.showCode; b.setAttribute("aria-expanded", String(S.showCode)); b.textContent = S.showCode ? "Hide the code" : "Show the code running"; if (d.children[1]) d.children[1].remove(); if (S.showCode) { d.append(await code(S.last)); d.scrollIntoView({ block: "start" }); } });
      d.append(b); body.append(d);
    } else if (S.id !== "c2000" && keep) { keep.remove(); S.showCode = false; }
    if (full && S.showCode && keep && keep.children[1]) keep.children[1].replaceWith(await code(v));
  }
  function open(id, v) { if (!CARDS[id]) return; S.id = id; S.showCode = false; body.replaceChildren(); box.hidden = false; box.dataset.card = id; draw(v); changed(true); }
  function close() { S.id = null; box.hidden = true; changed(false); }
  box.querySelector(".tb-close").addEventListener("click", close);
  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && !box.hidden) close(); });
  return { open, close, draw, shown: () => S.id, has: (id) => Boolean(CARDS[id]) };
}
