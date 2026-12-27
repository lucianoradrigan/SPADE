// The four screens of the bench. They write the numbers of the engine, rounded here and nowhere else, and keep the text
// they show in `shown`, so that a test can compare it with the engine (criterion K8).
export const PHASE_TEXT = ["OFF", "CHARGING", "READY", "RUNNING", "STOPPING", "TRIPPED", "E-STOP", "ALIGNING"];
export const PHASE_COLOR = ["#8fb3c2", "#f0c35a", "#6fb7cc", "#4fe08a", "#f0c35a", "#ff7a66", "#ff7a66", "#f0c35a"];
const LINE = ["#ff7a5f", "#f0c35a", "#6fa8ff"], DIM = "#8fb3c2", INK = "#d8f3fb";
export const fixed = (x, n) => { const s = x.toFixed(n); return Number(s) === 0 ? (0).toFixed(n) : s; };   // never "-0"

export function createScreens(world, trips) {
  const drive = world.screen("drive", "display", 1024, 576), hmi = world.screen("aux", "hmi_screen", 1216, 748), supply = world.screen("aux", "supply_display", 700, 300), torque = world.screen("shaft", "torque_display", 560, 280);
  const shown = {};
  const put = (s, t, x, y, px, color = INK, align = "left", weight = 600) => { s.g.fillStyle = color; s.g.font = `${weight} ${px}px system-ui, sans-serif`; s.g.textAlign = align; s.g.fillText(t, x, y); };
  const clear = (s, color = "#0b1a22") => { s.g.fillStyle = color; s.g.fillRect(0, 0, s.w, s.h); };
  function wave(s, scope, x, y, w, h) {
    s.g.strokeStyle = "#1d3a48"; s.g.lineWidth = 2; s.g.strokeRect(x, y, w, h); s.g.beginPath(); s.g.moveTo(x, y + h / 2); s.g.lineTo(x + w, y + h / 2); s.g.stroke();
    let top = 40; for (let i = 0; i < scope.n; i++) for (let k = 0; k < 3; k++) top = Math.max(top, Math.abs(scope.samples[4 * i + k]));
    top = Math.ceil(top / 50) * 50;
    LINE.forEach((c, k) => { s.g.strokeStyle = c; s.g.lineWidth = 4; s.g.beginPath(); for (let i = 0; i < scope.n; i++) s.g[i ? "lineTo" : "moveTo"](x + (w * i) / Math.max(1, scope.n - 1), y + h / 2 - (scope.samples[4 * i + k] / top) * h * 0.47); s.g.stroke(); });
    put(s, `±${top} A`, x + w - 10, y + 32, 28, DIM, "right", 500);
  }
  function trend(s, o, name, color, x, y, w, h, title, decimals) {
    put(s, title, x, y - 12, 28, DIM, "left", 500); s.g.strokeStyle = "#1d3a48"; s.g.lineWidth = 2; s.g.strokeRect(x, y, w, h);
    if (!o || !o.n) return;
    const c = o.signals.indexOf(name), ns = o.signals.length, at = (i, q) => o.data[3 * (i * ns + c) + q];
    let lo = Infinity, hi = -Infinity; for (let i = 0; i < o.n; i++) { lo = Math.min(lo, at(i, 0)); hi = Math.max(hi, at(i, 1)); }
    const pad = Math.max(1, 0.1 * (hi - lo)); lo -= pad; hi += pad;
    const X = (i) => x + (w * i) / Math.max(1, o.n - 1), Y = (v) => y + h - ((v - lo) / (hi - lo)) * h;
    s.g.fillStyle = color + "55"; s.g.beginPath(); for (let i = 0; i < o.n; i++) s.g[i ? "lineTo" : "moveTo"](X(i), Y(at(i, 1))); for (let i = o.n - 1; i >= 0; i--) s.g.lineTo(X(i), Y(at(i, 0))); s.g.fill();
    s.g.strokeStyle = color; s.g.lineWidth = 3; s.g.beginPath(); for (let i = 0; i < o.n; i++) s.g[i ? "lineTo" : "moveTo"](X(i), Y(at(i, 2))); s.g.stroke();
    put(s, fixed(hi - pad, decimals), x + w - 8, y + 26, 24, DIM, "right", 500); put(s, fixed(lo + pad, decimals), x + w - 8, y + h - 8, 24, DIM, "right", 500);
  }
  return {
    shown,
    draw(v, scope, overview, seconds) {
      Object.assign(shown, { k: v.k, speed: fixed(v.omega, 0), reference: fixed(v.reference, 0), bus: fixed(v.v_dc, 0), torque: fixed(v.torque_meter, 1), state: PHASE_TEXT[v.phase], source_a: fixed(v.source_a, 0) });
      const cause = v.phase === 5 ? trips(v.first_trip || v.trips).join(", ") : "";
      shown.cause = cause;
      clear(drive); drive.g.fillStyle = "#12303d"; drive.g.fillRect(0, 0, 1024, 84); put(drive, "SIMULATED", 36, 58, 44, "#f0c35a"); put(drive, `${shown.bus} V`, 988, 58, 44, "#6fb7cc", "right");
      put(drive, shown.speed, 36, 290, 200); put(drive, "rad/s", 988, 200, 64, "#6fb7cc", "right", 500); put(drive, `ref ${shown.reference}`, 988, 290, 64, DIM, "right", 500);
      put(drive, shown.state, 36, cause ? 430 : 480, 100, PHASE_COLOR[v.phase], "left", 700); if (cause) put(drive, cause, 36, 520, 56, "#ffb3a6", "left", 500); drive.done();
      clear(supply); put(supply, `${shown.bus} V`, 660, 135, 120, "#7dffb0", "right"); put(supply, v.resistor_on ? "BRAKING RESISTOR ON" : `source ${shown.source_a} A`, 40, 250, 46, v.resistor_on ? "#ff9d5c" : "#6fb7cc", "left", 500); supply.done();
      clear(torque); put(torque, shown.torque, 520, 150, 130, "#ffd27a", "right"); put(torque, "N·m shaft", 520, 235, 50, DIM, "right", 500); torque.done();
      clear(hmi, "#0c1820"); put(hmi, "TEST BENCH", 30, 56, 40); put(hmi, "SIMULATED", 1186, 56, 36, "#f0c35a", "right"); put(hmi, `Phase currents, last ${fixed(1000 * scope.n * scope.step_s, 0)} ms`, 30, 108, 28, DIM, "left", 500); wave(hmi, scope, 30, 122, 1156, 220);
      trend(hmi, overview, "omega", "#4fe08a", 30, 402, 560, 120, "Speed (rad/s), whole run", 0); trend(hmi, overview, "t_winding", "#ff9d5c", 626, 402, 560, 120, "Winding, uncalibrated (°C)", 0);
      trend(hmi, overview, "torque_shaft", "#ffd27a", 30, 590, 560, 120, "Shaft torque (N·m)", 0); trend(hmi, overview, "v_dc", "#7dc8ff", 626, 590, 560, 120, "Bus (V)", 0); hmi.done();
    },
  };
}
