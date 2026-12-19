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
  const labels = d.labels || {};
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
  const onMin = () => { mode("min", true); bubble.focus(); };
  const onClose = () => mode("closed", true);
  const onOpen = () => { mode("open", true); min.focus(); };
  const onKey = (e) => { if (e.key === "Escape" && root.dataset.mode === "open") { e.stopPropagation(); onMin(); } };
  back.addEventListener("click", onBack);
  min.addEventListener("click", onMin);
  close.addEventListener("click", onClose);
  bubble.addEventListener("click", onOpen);
  root.addEventListener("keydown", onKey);
  return () => {
    back.removeEventListener("click", onBack);
    min.removeEventListener("click", onMin);
    close.removeEventListener("click", onClose);
    bubble.removeEventListener("click", onOpen);
    root.removeEventListener("keydown", onKey);
  };
}
