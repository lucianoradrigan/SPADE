// A guided tour of 60 s. It presses the same buttons a person has, on a run of its own: nothing here is recorded or drawn apart.
// Each step: seconds, what it says, what it does and, if it must wait for the bench, for what.
const TOUR = [
  [8, "This is a simulated test bench: no motor and no board is connected. The one that turns is the motor on the left; the machine on the right is its load.", (b) => { b.view("bench"); b.rate(1); b.fresh("s5"); b.press("power", 1); }, (v) => v.phase === 2],
  [7, "Run. The controller is the same C code of the boards: it reads the currents and the angle, and decides the voltages 10,000 times per second.", (b) => { b.view("drive"); b.press("run"); }, (v) => v.phase === 3],
  [7, "Duty S5: it starts, works and brakes electrically, every 20 s. The rotation is shown slower than simulated, and the scene says so.", (b) => b.view("shaft")],
  [10, "Now 60 times faster. The motor heats up, and at each braking the resistor of the drive burns the energy. The temperatures are uncalibrated.", (b) => { b.view("motor"); b.rate(60); }],
  [8, "Three boards share the work. This card has the tasks of the C2000, what it measures next to the true value, and what was never measured on the board.", (b) => { b.rate(1); b.view("boards"); b.card("c2000"); }],
  [8, "A phase of the motor opens. The protection sees it and opens the output: look at the tower and at the drive.", (b) => { b.card(null); b.view("bench"); b.press("fault", 1, 1, 0); b.rate(b.loaded() ? 1 : 10); }, (v) => v.phase === 5],
  [9, "Back to that instant, 100 times slower. The bench computes it again: every value is the one it had.", (b) => b.trip()],
  [3, "The bench is yours. Rearm and Run to go on, or change anything. Save run keeps it with its report.", (b) => { b.present(); b.rate(1); b.view("bench"); }],
];

export function createTour(root, bench, values) {
  const box = root.querySelector(".tb-tour"), text = box.querySelector("p"), count = box.querySelector("span"), hold = box.querySelector('[data-tour="hold"]'), button = root.querySelector('[data-do="tour"]');
  const S = { on: false, held: false, step: 0, spent: 0, last: 0, timer: 0, sure: false };
  function show() { const total = TOUR.reduce((a, s) => a + s[0], 0), done = TOUR.slice(0, S.step).reduce((a, s) => a + s[0], 0) + Math.min(S.spent, TOUR[S.step][0]); text.textContent = TOUR[S.step][1]; count.textContent = `${S.step + 1} of ${TOUR.length} · ${Math.round(total - done)} s left`; hold.textContent = S.held ? "Go on" : "Pause"; }
  function enter(i) { S.step = i; S.spent = 0; show(); TOUR[i][2](bench); }
  function stop() { if (!S.on) return; S.on = false; clearInterval(S.timer); box.hidden = true; button.disabled = false; button.focus({ preventScroll: true }); }
  function next() { if (S.step + 1 < TOUR.length) enter(S.step + 1); else stop(); }
  function pause(on) { S.held = on; bench.pause(on); show(); }
  function tick() {
    const now = performance.now(), dt = (now - S.last) / 1000, [seconds, , , until] = TOUR[S.step]; S.last = now;
    if (!root.isConnected) return clearInterval(S.timer);
    if (!S.on || S.held) return;
    S.spent += Math.min(dt, 1); show();
    if (S.spent >= seconds && (!until || until(values()) || S.spent > seconds + 30)) next();                 // a slow computer gets the time it needs
  }
  function start() {
    if (S.on) return;
    if (!bench.untouched() && !S.sure) { S.sure = true; button.textContent = "Start a new run for the tour?"; setTimeout(() => { S.sure = false; button.textContent = "Guided tour (60 s)"; }, 6000); return; }
    button.textContent = "Guided tour (60 s)"; button.disabled = true; Object.assign(S, { on: true, held: false, sure: false, last: performance.now() }); box.hidden = false; enter(0); S.timer = setInterval(tick, 200); hold.focus({ preventScroll: true });
  }
  button.addEventListener("click", start); hold.addEventListener("click", () => pause(!S.held));
  box.querySelector('[data-tour="next"]').addEventListener("click", () => { if (S.held) pause(false); const until = TOUR[S.step][3]; if (!until || until(values())) next(); else S.spent = TOUR[S.step][0]; });
  box.querySelector('[data-tour="exit"]').addEventListener("click", () => { if (S.held) pause(false); stop(); });
  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.on) { if (S.held) pause(false); stop(); } });
  return { stop, state: S };
}
