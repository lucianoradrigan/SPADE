// The whole run under the scene: lowest, mean and highest value of one signal, the events, and a cursor that takes the
// bench back to any instant.
export const clock = (t) => { const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t - 3600 * h - 60 * m; return `${h}:${String(m).padStart(2, "0")}:${s.toFixed(s % 1 && t < 600 ? 2 : 0).padStart(t < 600 && s % 1 ? 5 : 2, "0")}`; };
const LEVEL = { trip: "bad", emergency_stop: "bad", fault_injected: "bad", link_cut: "bad", link_lost: "bad", detector_alarm: "warn", resistor_on: "warn", refused: "warn", run: "good", ready: "good", stopped: "good", mode_complete: "good", rearm: "good", angle_found: "good", angle_not_found: "bad" };

export function createTimeline(root, style, texts, onSeek) {
  const c = root.querySelector(".tb-line"), g = c.getContext("2d"), pick = root.querySelector(".tb-signal"), S = { o: null, events: [], end: 0, at: null, drag: false, w: 0, h: 0 };
  const left = 52, right = 10, top = 8, bottom = 22;
  const color = (n, d) => (style.getPropertyValue(n) || d).trim() || d;
  const X = (t) => left + ((S.w - left - right) * t) / Math.max(S.end, 1e-9), when = (x) => Math.max(0, Math.min(S.end, ((x - left) / (S.w - left - right)) * S.end));
  function draw() {
    const r = c.getBoundingClientRect(), k = Math.min(devicePixelRatio || 1, 2); if (!r.width) return;
    S.w = r.width; S.h = r.height; if (c.width !== Math.round(r.width * k)) { c.width = Math.round(r.width * k); c.height = Math.round(r.height * k); }
    g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, S.w, S.h);
    const ink = color("--st-text-color", "#e2e8f0"), line = color("--st-border-color", "#2b465d"), main = color("--st-primary-color", "#38bdf8"), h = S.h - top - bottom;
    g.strokeStyle = line; g.strokeRect(left, top, S.w - left - right, h); g.font = "12px system-ui, sans-serif"; g.fillStyle = ink;
    const o = S.o;
    if (o && o.n > 0) {
      const s = o.signals.indexOf(pick.value), ns = o.signals.length, v = (i, q) => o.data[3 * (i * ns + s) + q];
      let lo = Infinity, hi = -Infinity; for (let i = 0; i < o.n; i++) { lo = Math.min(lo, v(i, 0)); hi = Math.max(hi, v(i, 1)); }
      const pad = Math.max(0.5, 0.08 * (hi - lo)), Y = (x) => top + h - ((x - lo + pad) / (hi - lo + 2 * pad)) * h, x = (i) => X((i + 0.5) * o.bin_s);
      g.fillStyle = main + "55"; g.beginPath(); for (let i = 0; i < o.n; i++) g[i ? "lineTo" : "moveTo"](x(i), Y(v(i, 1))); for (let i = o.n - 1; i >= 0; i--) g.lineTo(x(i), Y(v(i, 0))); g.fill();
      g.strokeStyle = main; g.lineWidth = 1.5; g.beginPath(); for (let i = 0; i < o.n; i++) g[i ? "lineTo" : "moveTo"](x(i), Y(v(i, 2))); g.stroke(); g.lineWidth = 1;
      g.fillStyle = ink; g.textAlign = "right"; g.fillText(hi.toFixed(0), left - 6, top + 12); g.fillText(lo.toFixed(0), left - 6, top + h);
    }
    for (const e of S.events) { const l = LEVEL[e.event]; if (!l) continue; g.fillStyle = l === "bad" ? "#ef4444" : l === "warn" ? "#f59e0b" : "#22c55e"; g.fillRect(X(e.t_s) - 1, top, 2, l === "good" ? 8 : h); }
    g.fillStyle = ink; g.textAlign = "left"; if (S.at === null || X(S.at) > left + 90) g.fillText("0", left, S.h - 6); if (S.at === null || X(S.at) < S.w - 190) { g.textAlign = "right"; g.fillText(clock(S.end), S.w - right, S.h - 6); }
    if (S.at !== null) { const p = X(S.at); g.strokeStyle = ink; g.lineWidth = 2; g.beginPath(); g.moveTo(p, top - 4); g.lineTo(p, top + h + 4); g.stroke(); g.lineWidth = 1; g.textAlign = p > S.w / 2 ? "right" : "left"; g.fillText(clock(S.at), p + (p > S.w / 2 ? -6 : 6), S.h - 6); }
    const now = S.at === null ? S.end : S.at; c.setAttribute("aria-valuemin", "0"); c.setAttribute("aria-valuemax", S.end.toFixed(1)); c.setAttribute("aria-valuenow", now.toFixed(1)); c.setAttribute("aria-valuetext", `${clock(now)} of ${clock(S.end)}`);
  }
  const seek = (t) => { S.at = t; onSeek(t); draw(); };
  c.addEventListener("pointerdown", (e) => { if (S.end <= 0) return; S.drag = true; c.setPointerCapture(e.pointerId); seek(when(e.offsetX)); });
  c.addEventListener("pointermove", (e) => { if (S.drag) seek(when(e.offsetX)); });
  c.addEventListener("pointerup", () => { S.drag = false; });
  c.addEventListener("keydown", (e) => { const s = { ArrowLeft: -0.01, ArrowRight: 0.01, PageDown: -0.1, PageUp: 0.1 }[e.key], from = S.at === null ? S.end : S.at; if (s) seek(Math.max(0, Math.min(S.end, from + s * S.end))); else if (e.key === "Home") seek(0); else if (e.key === "End") seek(S.end); else return; e.preventDefault(); });
  pick.addEventListener("change", draw);
  const list = root.querySelector(".tb-events");
  function describe(e) {
    const t = texts.events[e.event] || e.event; let more = "";
    if (e.event === "trip") more = `: ${texts.trips(e.a).join(", ")}`;
    else if (e.event === "fault_injected") more = `: ${texts.faults[e.a] || ""}`;
    else if (e.event === "segment") more = `: ${texts.segment(e.a)}, cycle ${e.b + 1}`;
    else if (e.event === "setpoint" || e.event === "load") more = `: ${e.a}`;
    else if (e.event === "refused") more = `: ${texts.refused(e.a, e.b)}`;
    else if (e.event === "angle_found") more = `; its true error is ${e.a.toFixed(1)}° electrical`;
    else if (e.event === "angle_not_found") more = `: ${texts.align[e.a]}`;
    else if (e.event === "resistor_on") more = ` at ${e.a.toFixed(0)} V`;
    else if (e.event === "link_cut" || e.event === "link_restored") more = `: ${e.a === 1 ? "C2000 to ESP32-S3" : "ESP32-S3 to Raspberry Pi 5"}`;
    return `${clock(e.t_s)}  ${t}${more}`;
  }
  const seen = new ResizeObserver(draw); seen.observe(c);
  return {
    set(o, end) { if (o) S.o = o; S.end = end; draw(); },
    at(t) { S.at = t; draw(); }, cursor: () => S.at, events: () => S.events, describe,
    add(events) { if (!events.length) return; S.events.push(...events); if (S.events.length > 2048) S.events.splice(0, S.events.length - 2048); for (const e of events) { const li = document.createElement("li"), b = document.createElement("button"); b.type = "button"; b.textContent = describe(e); b.addEventListener("click", () => seek(e.t_s)); li.append(b); list.prepend(li); while (list.children.length > 60) list.lastChild.remove(); } },
    clear() { Object.assign(S, { o: null, events: [], end: 0, at: null }); list.replaceChildren(); draw(); },
    dispose() { seen.disconnect(); },
  };
}
