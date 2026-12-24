// Ported from the prototype's script (setState, wave, beat, visibility pause). Python sends
// {state, label, progress, compact, beat, name, tagline, images: {base, hand} | null, figure: {digest, svg?} | null, since}.
const CLASS = { idle: "idle", listening: "listening", thinking: "thinking", using_tool: "tool", extracting: "extracting",
  awaiting_confirmation: "awaiting", confirmed: "confirmed", running: "running", results_ready: "results", error: "error", unavailable: "unavailable" };
const LABELS = { idle: "Ready", listening: "Listening…", thinking: "Thinking…", using_tool: "Working…", extracting: "Reading the datasheet…",
  awaiting_confirmation: "Waiting for your confirmation", confirmed: "Launched", running: "Simulation running", results_ready: "Results ready (simulated)",
  error: "Error", unavailable: "Assistant unavailable: local model not running" };
const SILHOUETTE = '<svg class="rad-silhouette" viewBox="0 0 100 120" aria-hidden="true"><circle cx="50" cy="32" r="22" fill="#2a2640"/>' +
  '<path d="M8 120c0-30 18-50 42-50s42 20 42 50z" fill="#2a2640"/></svg>';

const BUSY = ["thinking", "using_tool", "extracting"];
const GREET_S = 1.6;  // the length of rad-wave (avatar.css)
const TALK_MS = 2600;

// 2026-12-08: Luciano's figure (phd-radrigan.svg) animates itself from data-state on its <svg>: "speaking" (mouth and
// arms) and "greeting" (left arm) in its own <style>; "thinking" is added in avatar.css. Rest: breathing and blinking.
function pose(root, d, svgHost) {
  const svg = svgHost && svgHost.querySelector("svg");
  if (!svg) return;
  const speaking = d.speaking || root.classList.contains("talk");
  const waving = !!(svg.querySelector("#arm-left.wave"));
  svg.dataset.state = speaking ? "speaking" : BUSY.includes(d.state) ? "thinking" : waving ? "greeting" : "idle";
}

export default function (component) {
  render(component);
  const d = component.data;
  // a mount that got only the digest may run before the one that brings the SVG text: redraw when it arrives
  if (d && d.figure && !d.figure.svg && !(window.__radAvatarSvg || {})[d.figure.digest]) {
    window.addEventListener("rad-avatar-svg", (e) => { if (e.detail === d.figure.digest) render(component); });
  }
}

function render(component) {
  const { data, parentElement, setStateValue } = component;
  const root = parentElement.querySelector(".rad-root");
  if (!root || !data) return;
  const d = data;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const figure = root.querySelector(".rad-figure");
  const hand = root.querySelector(".rad-hand");
  // 2026-12-07: the animated SVG figure (assets/assistant/figure.svg). Python sends its text once per page run; every
  // later mount takes it from this window-wide cache (by digest). Without it, the two image layers are used.
  const cache = (window.__radAvatarSvg = window.__radAvatarSvg || {});
  if (d.figure && d.figure.svg && !cache[d.figure.digest]) {
    cache[d.figure.digest] = d.figure.svg;
    window.dispatchEvent(new CustomEvent("rad-avatar-svg", { detail: d.figure.digest }));
  }
  const svgText = d.figure ? cache[d.figure.digest] : null;
  let svgHost = root.querySelector(".rad-svg");
  if (svgText) {
    if (!svgHost) { svgHost = document.createElement("div"); svgHost.className = "rad-svg"; figure.prepend(svgHost); }
    if (svgHost.dataset.digest !== d.figure.digest) { svgHost.innerHTML = svgText; svgHost.dataset.digest = d.figure.digest; }
  }
  const hasSvg = !!(svgHost && svgHost.firstElementChild);
  // images: set once (the data URIs are resent on every rerun, but the DOM keeps them)
  if (hasSvg) {
    root.classList.remove("no-assets");
  } else if (d.images && d.images.base) {
    const base = root.querySelector(".rad-base");
    if (base.dataset.src !== d.images.digest) { base.src = d.images.base; hand.src = d.images.hand; base.dataset.src = d.images.digest; }
    root.classList.remove("no-assets");
  } else if (!root.classList.contains("no-assets")) {
    root.classList.add("no-assets");
    figure.insertAdjacentHTML("afterbegin", SILHOUETTE);
  }
  root.querySelector(".rad-name").textContent = d.name || "SPADE assistant";
  root.querySelector(".rad-tag").textContent = d.tagline || "AI assistant · local model";
  const prev = root.dataset.state;
  root.className = "rad-root rad-dark s-" + (CLASS[d.state] || "idle") + (d.compact ? " compact" : "") + (root.classList.contains("no-assets") ? " no-assets" : "")
    + (d.speaking ? " speaking" : "") + (hasSvg ? " has-svg" : "");
  root.dataset.state = d.state;
  const text = d.label || LABELS[d.state] || d.state;
  const statusText = root.querySelector(".rad-status-text");
  statusText.textContent = text;
  // 2026-12-07 (Luciano: "que el usuario sepa que está pensando"): while the agent works, count the seconds
  if (root._tick) { clearInterval(root._tick); root._tick = null; }
  if (d.since && BUSY.includes(d.state)) {
    const show = () => {
      if (!root.isConnected) { clearInterval(root._tick); return; }
      statusText.textContent = text + " " + Math.max(0, Math.round((Date.now() - d.since) / 1000)) + " s";
    };
    show();
    root._tick = setInterval(show, 1000);
  }
  root.querySelector(".rad-bar").style.width = d.state === "running" && d.progress != null ? Math.round(d.progress * 100) + "%" : "0";
  // one wave when a reply starts streaming; one beat per increment of d.beat (streamed words)
  const waver = hasSvg ? svgHost.querySelector("#arm-left") : hand;
  // the greeting: once per page load. Each repaint mounts a new avatar, so a repaint during the wave continues it
  // (negative delay) instead of restarting or cutting it.
  if (!reduced && d.wave && waver) {
    const now = Date.now();
    if (!window.__radGreetT) window.__radGreetT = now;
    const ago = (now - window.__radGreetT) / 1000;
    if (ago < GREET_S) { waver.style.animationDelay = -ago + "s"; waver.classList.add("wave"); }
  }
  root.dataset.wave = String(d.wave || 0);
  // after an answer: the figure speaks for a moment (class "talk" for TALK_MS)
  if (!reduced && d.talk && root.dataset.talk !== String(d.talk)) {
    root.classList.add("talk");
    setTimeout(() => { root.classList.remove("talk"); pose(root, d, svgHost); }, TALK_MS);
  }
  root.dataset.talk = String(d.talk || 0);
  pose(root, d, svgHost);
  if (!reduced && d.beat && root.dataset.beat !== String(d.beat)) { figure.classList.remove("beat"); void figure.offsetWidth; figure.classList.add("beat"); }
  root.dataset.beat = String(d.beat || 0);
  // pause animations while the tab is hidden
  if (!root.dataset.vis) {
    root.dataset.vis = "1";
    document.addEventListener("visibilitychange", () => root.classList.toggle("paused", document.hidden));
  }
  // AI-N39: report only when Python asks (the demo page). Setting the component's state requests a rerun, and on the
  // Assistant page every repaint is a new component, so reporting there restarted the script in the middle of a turn.
  if (d.report_env && setStateValue && prev !== d.state) {
    setStateValue("env", { reduced_motion: reduced, state: d.state, has_assets: !root.classList.contains("no-assets") });
  }
}
