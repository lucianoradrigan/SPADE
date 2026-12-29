// Plan 2026-12-19, F5: the floating assistant panel. No library, no CDN. Reports the panel's mode (open / min / closed)
// as a state value, so it persists across pages in st.session_state, and "back" as a trigger (Python opens the chat).
export default function (component) {
  const { data, parentElement, setStateValue, setTriggerValue } = component;
  const d = data || {};
  const root = parentElement.querySelector(".spade-dock");
  if (!root) return;
  const colours = d.colours || {};
  for (const [k, v] of Object.entries(colours)) root.style.setProperty(`--dock-${k}`, v);
  const set = (sel, text) => { const el = root.querySelector(sel); if (el) el.textContent = text || ""; };
  set(".dock-title", d.title);
  set(".dock-text", d.text);
  set(".dock-summary", d.summary);
  for (const [sel, items] of [[".dock-steps", d.steps || []], [".dock-explore", d.explore || []]]) {
    const list = root.querySelector(sel);
    list.replaceChildren(...items.map((t) => { const li = document.createElement("li"); li.textContent = t; return li; }));
  }
  root.querySelectorAll(".dock-face").forEach((img) => { if (d.face) img.setAttribute("src", d.face); else img.removeAttribute("src"); });
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; e.textContent = text || ""; return e; };
  const findings = d.findings || [];
  root.querySelector(".dock-findings").replaceChildren(...findings.map((f) => {
    const li = el("li", f.level === "unrealistic" ? "is-far" : "");
    li.append(el("strong", "", f.what), el("span", "dock-usual", f.usual), el("span", "dock-why", f.why));
    return li;
  }));
  const suggested = d.suggested || [];
  root.querySelector(".dock-suggested").hidden = !suggested.length;
  set(".dock-suggest-title", d.suggest_title);
  root.querySelector(".dock-values").replaceChildren(...suggested.flatMap((s) => [el("dt", "", s.label), el("dd", "", `${s.current} → ${s.value}`)]));
  const sources = root.querySelector(".dock-sources");
  sources.hidden = !(d.sources || []).length;
  sources.querySelector("summary").textContent = d.sources_title || "";
  sources.querySelector("ul").replaceChildren(...(d.sources || []).map((s) => {
    const li = el("li", "", s.url ? "" : s.text);
    if (s.url) { const a = el("a", "", s.text); a.href = s.url; a.target = "_blank"; a.rel = "noopener noreferrer"; li.append(a); }
    return li;
  }));
  const labels = d.labels || {};
  const apply = root.querySelector(".dock-apply");
  const keep = root.querySelector(".dock-keep");
  apply.hidden = !(labels.apply && suggested.length);
  keep.hidden = !labels.keep;
  apply.textContent = labels.apply || "";
  keep.textContent = labels.keep || "";
  if (labels.back) set(".dock-back", labels.back);
  const mode = (m, report) => {
    root.classList.toggle("is-open", m === "open");
    root.classList.toggle("is-min", m === "min");
    root.classList.toggle("is-closed", m === "closed");
    root.dataset.mode = m;
    // the content key goes with the mode: Python adopts it only for the same content, before it renders the next run
    if (report && setStateValue) setStateValue("mode", { mode: m, key: d.key || "" });
  };
  mode(d.mode || "open", false);
  const back = root.querySelector(".dock-back");
  const min = root.querySelector(".dock-min");
  const close = root.querySelector(".dock-close");
  const bubble = root.querySelector(".dock-bubble");
  const onBack = () => { if (setTriggerValue) setTriggerValue("back", Date.now()); };
  const onApply = () => { if (setTriggerValue) setTriggerValue("answer", { answer: "apply", key: d.report_key || "" }); };
  const onKeep = () => { if (setTriggerValue) setTriggerValue("answer", { answer: "keep", key: d.report_key || "" }); };
  const onMin = () => { mode("min", true); bubble.focus(); };
  const onClose = () => mode("closed", true);
  const onOpen = () => { mode("open", true); min.focus(); };
  const onKey = (e) => { if (e.key === "Escape" && root.dataset.mode === "open") { e.stopPropagation(); onMin(); } };
  back.addEventListener("click", onBack);
  apply.addEventListener("click", onApply);
  keep.addEventListener("click", onKeep);
  min.addEventListener("click", onMin);
  close.addEventListener("click", onClose);
  bubble.addEventListener("click", onOpen);
  root.addEventListener("keydown", onKey);
  return () => {
    back.removeEventListener("click", onBack);
    apply.removeEventListener("click", onApply);
    keep.removeEventListener("click", onKeep);
    min.removeEventListener("click", onMin);
    close.removeEventListener("click", onClose);
    bubble.removeEventListener("click", onOpen);
    root.removeEventListener("keydown", onKey);
  };
}
