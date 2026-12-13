// CouncilFlow interactive page. Scripted and illustrative: nothing here reads or records a real run.
(function () {
  "use strict";
  const root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  /* ---------- Data: one frozen script per dataset. Everything else is derived from it. ---------- */

  const LABEL = { owner: "Owner", planner: "Planner", manager: "Manager", worker: "Worker", tester: "Tester", reviewer: "Reviewer", lead: "Lead", verifier: "Verifier" };
  const ALLOWED = {
    v1: ["owner", "planner", "manager", "worker", "tester", "reviewer"],
    x2: ["owner", "lead", "planner", "worker", "verifier"],
    sim: ["owner", "planner", "manager", "worker", "tester", "reviewer"]
  };
  const GATE = { v1: "tester", x2: "verifier", sim: "tester" };
  const LANES = [
    { id: "owner", label: "Owner" }, { id: "planner", label: "Planner" }, { id: "manager", label: "Manager" },
    { id: "workerA", label: "Worker A" }, { id: "workerB", label: "Worker B" }, { id: "tester", label: "Tester" }, { id: "reviewer", label: "Reviewer" }
  ];

  const CMD = "python demo/receipt/receipt_calculator.py --item rice 2 30000 kg --item onions 1 43000 kg";
  const st = (role, title, action, artifact, short, result, extra) => Object.assign({ role, title, action, artifact, short, result }, extra);

  const SCRIPTS = {
    v1: {
      name: "v1, frozen legacy: the Codex-native $council-flow skill",
      steps: [
        st("owner", "Sets the objective and approved scope", "The Owner states the objective, the approved paths and what done looks like.", "objective", "objective", "Objective and scope are fixed before planning begins."),
        st("planner", "Writes the plan and acceptance criteria", "The Planner decomposes the objective into tasks, dependencies and checkable acceptance criteria.", "plan", "plan", "The plan is ready to dispatch and the acceptance is written down."),
        st("manager", "Accepts the plan and assigns a fresh Worker", "The Manager validates the plan and sends one bounded job to a fresh Worker. It writes no application code.", "job packet", "packet", "One bounded job goes to a fresh Worker."),
        st("worker", "Implements the bounded task and reports evidence", "The Worker changes only what the job allows, runs its own checks and reports a candidate. It cannot approve its own work.", "candidate diff", "diff", "A candidate arrives with its changed files and evidence."),
        st("tester", "Runs the original acceptance on the exact candidate", "A separate Tester executes the original acceptance against that candidate. It repairs nothing.", "test output", "test output", "FAIL: one acceptance criterion is unmet on this candidate.", { verify: "fail", reason: "One acceptance criterion is unmet on the exact candidate." }),
        st("manager", "Decides rework and replies to the failed check", "The Manager records the decision from the evidence: rework, with the failed criterion and its evidence attached. A failed check cannot be accepted.", "failure reason", "unmet criterion", "Rework is decided and the failure reason travels with it.", { shard: true }),
        st("worker", "A fresh Worker repairs under unchanged criteria", "A new Worker instance repairs the candidate. The criteria do not change.", "failure reason and packet", "unmet criterion", "A new candidate arrives under the same criteria.", { shard: true, via: "rework" }),
        st("tester", "Runs the same acceptance on the repaired candidate", "The Tester executes the original acceptance again, on the repaired candidate.", "test output", "test output", "PASS: the original acceptance holds on the repaired candidate.", { verify: "pass" }),
        st("reviewer", "Compares plan, candidate and evidence, then reruns the Tester's command", "The Reviewer compares the frozen plan, the Worker candidate and the Tester's evidence, then reruns the Tester's declared command itself. It does not implement or change criteria.", "review report", "review", "PASS: the rerun matches the Tester's result, which shows repeatability for that command only.", { verify: "pass" }),
        st("manager", "Records the decision from evidence: accept", "The Manager records an accept decision, because the evidence supports every criterion.", "decision", "decision", "Accepted on the recorded evidence."),
        st("planner", "Checks the result against the original acceptance", "The Planner repeats its source checks and compares the result with the original acceptance, not a rewritten checklist.", "plan check", "plan check", "The result is checked against the original acceptance."),
        st("owner", "Receives the result in plain language", "The Manager gives the Owner a concise natural-language result. The Owner keeps overall authority.", "result", "result", "The Owner receives the result.")
      ]
    },
    x2: {
      name: "2.x: the Claude Code plugin /councilflow:flow",
      steps: [
        st("owner", "Gives the task", "The Owner runs /councilflow:flow with a task.", "task", "task", "The task enters the run."),
        st("lead", "Pins the criteria, classifies the task and runs preflight", "The Lead, which is the main session, pins the acceptance criteria, classifies the task with deterministic rules and checks the mandatory capabilities.", "pinned criteria", "criteria", "Criteria are pinned and preflight is recorded."),
        st("planner", "Decomposes the task and drafts the packet, unless the size gate skips it", "The Planner decomposes the task, finds risks and writes the packet draft. Only the size gate may skip it, and skipping it skips nothing else.", "packet draft", "packet draft", "A packet draft goes back to the Lead."),
        st("lead", "Accepts the packet and dispatches a fresh Worker", "The Lead checks the packet and dispatches a fresh Worker for attempt 1.", "packet", "packet", "A fresh Worker holds the packet."),
        st("worker", "Implements the pinned criteria and returns a report with no verdict", "The Worker implements the pinned criteria without changing them. It may not issue a verdict or approve its own work.", "worker report", "report", "A report with the candidate and its evidence comes back."),
        st("lead", "Runs the command check, then dispatches the Verifier with a nonce", "The Lead runs the criterion commands as a check, which is not independent, then dispatches the Verifier with a one-time nonce.", "check and nonce", "nonce", "The Verifier is dispatched; the command check alone cannot finish the run."),
        st("verifier", "Reruns the commands and judges independently", "The Verifier reruns the commands, inspects the change and returns a verdict that echoes the nonce.", "verdict", "verdict", "FAIL: the verdict names the unmet criterion.", { verify: "fail", reason: "The verdict names an unmet criterion." }),
        st("lead", "Sends rework: same criteria plus prior_failure", "The Lead keeps the criteria unchanged and sends the failure to a new attempt as prior_failure.", "prior_failure", "unmet criterion", "Attempt 2 of 3 is prepared under the same criteria.", { shard: true }),
        st("worker", "A fresh Worker repairs, attempt 2 of 3", "A new Worker instance receives the same criteria plus prior_failure and repairs the candidate.", "prior_failure and packet", "unmet criterion", "A new report arrives.", { shard: true, via: "rework" }),
        st("lead", "Runs the check again and dispatches the Verifier with a new nonce", "The Lead repeats the command check and dispatches the Verifier with a new nonce.", "check and nonce", "nonce", "A new Verifier dispatch is recorded."),
        st("verifier", "Reruns the commands and judges independently", "The Verifier reruns the commands again and returns a verdict that echoes the new nonce.", "verdict", "verdict", "PASS: the verdict echoes the nonce and the criteria hold.", { verify: "pass" }),
        st("lead", "Ends the run as verified only after every gate passes", "The Lead ends the run as verified only when the evidence checks pass. Three failed attempts would escalate to the Owner.", "end status", "verified", "The run ends verified."),
        st("owner", "Receives the result", "The Owner receives the result and the evidence that backs it.", "result", "result", "The Owner receives the result.")
      ]
    },
    sim: {
      name: "Receipt discount, scripted simulation",
      steps: [
        st("owner", "A task enters", "The Owner submits the task: add a discount option to a receipt calculator.", "task", "task", "The task is accepted into the run.",
          { stage: "01 Task", who: ["owner"], log: ["task    Add a discount option to a receipt calculator"] }),
        st("planner", "Requirements and acceptance criteria", "The Planner decomposes the task into requirements and checkable acceptance criteria.", "plan", "plan", "Two criteria are written down before any code.",
          { stage: "02 Plan", who: ["planner"], log: ["plan    C1  --discount 10 prints Total = Rp92,700", "plan    C2  a discount over 100 percent never makes the total negative"] }),
        st("manager", "The work is organized and assigned", "The Manager splits the plan into two independent portions: A is the discount logic, B is the CLI flag and tests.", "job packets", "packets", "Two bounded jobs are ready.",
          { stage: "03 Assign", who: ["manager"], log: ["packet  A  discount logic", "packet  B  CLI flag and tests"] }),
        st("worker", "Two Workers implement independent portions", "Worker A writes the discount logic and Worker B writes the CLI flag and tests, each in the portion its job allows.", "candidate diffs", "diffs", "Two diffs come back with their evidence.",
          { stage: "04 Implement (attempt 1)", label: "Workers", who: ["workerA", "workerB"], log: ["diff    A  discount logic, no upper limit", "diff    B  CLI flag and tests"] }),
        st("tester", "The Tester runs both acceptance commands", "The Tester runs both acceptance commands on the exact candidate.", "test output", "test output", "FAIL: C2 breaks. A discount of 110 makes the total negative and format_rupiah raises ValueError.",
          { stage: "05 Test (attempt 1)", who: ["tester"], verify: "fail", reason: "A discount of 110 makes the total negative, so format_rupiah raises ValueError.",
            status: { tester: "FAIL" }, log: ["$ " + CMD + " --discount 10", "Total = Rp92,700    C1 PASS", "$ " + CMD + " --discount 110", "ValueError: amount must be a finite nonnegative Decimal    C2 FAIL"] }),
        st("manager", "The Manager sends rework", "The Manager keeps the criteria unchanged, attaches the failed check and sends rework to a fresh Worker.", "failure reason", "negative amount", "Rework is decided and the reason travels with it.",
          { stage: "07 Decide (rework)", who: ["manager"], shard: true, status: { manager: "rework" }, log: ["decision  rework: C2 failed, criteria unchanged", "assign    fresh Worker for portion A"] }),
        st("worker", "A fresh Worker clamps the discount at the total", "A new Worker instance clamps the discount at the total, under the same criteria.", "candidate diff", "negative amount", "A repaired diff comes back.",
          { stage: "04 Implement (attempt 2)", label: "Worker", who: ["workerA"], shard: true, via: "rework", log: ["diff    A  clamp the discount at the total"] }),
        st("tester", "The Tester runs both commands again", "The Tester runs the same two commands on the repaired candidate.", "test output", "test output", "PASS: both criteria hold, and a discount of 110 now prints Total = Rp0.",
          { stage: "05 Test (attempt 2)", who: ["tester"], verify: "pass", status: { tester: "PASS" }, log: ["$ " + CMD + " --discount 10", "Total = Rp92,700    C1 PASS", "$ " + CMD + " --discount 110", "Total = Rp0    C2 PASS"] }),
        st("reviewer", "A fresh perspective reruns the same commands", "The Reviewer compares the plan, the candidate and the Tester's evidence, then reruns the same two commands itself.", "review report", "review", "PASS: the Reviewer's rerun gives the same output.",
          { stage: "06 Review", who: ["reviewer"], verify: "pass", status: { reviewer: "PASS" }, log: ["review  reran both commands: same output", "review  plan, candidate and evidence agree"] }),
        st("manager", "The Manager evaluates the results and accepts", "The Manager evaluates the evidence. No correction is needed, so execution ends.", "decision", "decision", "Accepted on the recorded evidence.",
          { stage: "07 Decide (accept)", who: ["manager"], status: { manager: "accepted" }, log: ["decision  accept"] }),
        st("owner", "The completed result is presented", "The Owner receives the result: 10 percent off Rp103,000 is Rp10,300 off, so the total is Rp92,700.", "result", "result", "The Owner receives Total = Rp92,700.",
          { stage: "08 Deliver", who: ["owner"], status: { owner: "received" }, log: ["result  10 percent off Rp103,000 is Rp10,300 off", "result  Total = Rp92,700"] })
      ]
    }
  };

  // Node positions are [x, y] in each viewBox. "name>name" is a directed edge, ":rework" marks the persistent rework return edge.
  const GRAPH = {
    v1: {
      edges: ["owner>planner", "planner>manager", "manager>worker", "worker>tester", "tester>manager", "tester>reviewer", "reviewer>manager", "manager>planner", "planner>owner", "manager>worker:rework"],
      wide: { vb: [760, 340], owner: [70, 170], planner: [215, 65], manager: [380, 170], worker: [545, 65], tester: [690, 170], reviewer: [545, 275] },
      narrow: { vb: [360, 470], owner: [70, 55], planner: [290, 55], manager: [70, 235], worker: [290, 235], tester: [290, 415], reviewer: [70, 415] }
    },
    x2: {
      edges: ["owner>lead", "lead>planner", "planner>lead", "lead>worker", "worker>lead", "lead>verifier", "verifier>lead", "lead>owner", "lead>worker:rework"],
      wide: { vb: [760, 380], owner: [75, 190], lead: [380, 190], planner: [380, 52], worker: [685, 190], verifier: [380, 328] },
      narrow: { vb: [360, 470], owner: [70, 60], planner: [290, 60], lead: [180, 235], worker: [290, 410], verifier: [70, 410] }
    }
  };

  (function freeze(o) { Object.getOwnPropertyNames(o).forEach((k) => { if (o[k] && typeof o[k] === "object" && !Object.isFrozen(o[k])) freeze(o[k]); }); Object.freeze(o); })(SCRIPTS);

  const edgeKey = (steps, j) => (j > 0 ? steps[j - 1].role + ">" + steps[j].role + (steps[j].via ? ":" + steps[j].via : "") : null);

  function validate(S) {
    const err = [];
    Object.keys(S).forEach((k) => {
      const steps = S[k].steps, ok = ALLOWED[k];
      if (!steps || !steps.length) { err.push(k + ": no steps"); return; }
      steps.forEach((s, j) => {
        ["role", "title", "action", "artifact", "short", "result"].forEach((f) => { if (!s[f] || !String(s[f]).trim()) err.push(k + "[" + j + "]: " + f + " is empty"); });
        if (!ok.includes(s.role)) err.push(k + "[" + j + "]: role " + s.role + " is not allowed here");
        if (s.verify && s.verify !== "pass" && s.verify !== "fail") err.push(k + "[" + j + "]: bad verify value");
        if (k === "sim") {
          if (!s.stage) err.push(k + "[" + j + "]: stage is empty");
          if (!s.who || !s.who.length || s.who.some((l) => !LANES.some((x) => x.id === l))) err.push(k + "[" + j + "]: bad lane list");
          if (!s.log || !s.log.length) err.push(k + "[" + j + "]: log is empty");
        }
        if (s.verify === "fail") {
          if (!s.reason) err.push(k + "[" + j + "]: a fail step needs a reason");
          const w = steps.findIndex((x, q) => q > j && x.role === "worker");
          const p = steps.findIndex((x, q) => q > j && x.verify === "pass");
          if (w < 0 || p < 0 || w > p) err.push(k + "[" + j + "]: a fail must be followed by a Worker step and then a pass");
        }
        if (GRAPH[k] && j > 0 && !GRAPH[k].edges.includes(edgeKey(steps, j))) err.push(k + "[" + j + "]: no edge " + edgeKey(steps, j));
      });
      if (steps.filter((s) => s.verify === "fail").length !== 1) err.push(k + ": expected exactly one failed verification");
      const gate = steps.findIndex((s) => s.role === GATE[k] && s.verify === "pass");
      if (gate < 0 || steps[steps.length - 1].role !== "owner" || gate > steps.length - 2) err.push(k + ": the Owner result must come after a passed " + GATE[k] + " step");
    });
    return err;
  }

  /* ---------- Pure reducer ---------- */

  const init = (script) => ({ script, i: -1, playing: false, selectedRole: null, done: false });
  function next(s, e) {
    const n = SCRIPTS[s.script].steps.length;
    const advance = (keepPlaying) => { const i = s.i + 1; return Object.assign({}, s, { i, done: i === n - 1, playing: keepPlaying && i < n - 1 }); };
    switch (e.type) {
      case "play": return s.done ? Object.assign(init(s.script), { playing: true }) : Object.assign({}, s, { playing: true });
      case "pause": return Object.assign({}, s, { playing: false });
      case "restart": return init(s.script);
      case "step": return s.done ? Object.assign({}, s, { playing: false }) : advance(false);
      case "tick": return !s.playing || s.done ? s : advance(true);
      case "selectRole": return Object.assign({}, s, { selectedRole: s.selectedRole === e.role ? null : e.role });
      case "setScript": return init(e.script);
      default: return s;
    }
  }

  /* ---------- Shared state, clock and visibility gates ---------- */

  const STEP_MS = 2800, TRAVEL = 1100;
  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  const wideMq = window.matchMedia("(min-width: 640px)");
  let reduced = mq.matches;
  const vis = { hero: false, workflow: false, simulation: false, showcase: false };
  const stores = {
    wf: { state: init("v1"), age: STEP_MS, built: "", logged: -1, logScript: "" },
    sim: { state: init("sim"), age: STEP_MS, logged: -1 }
  };
  const ui = { arch: null };
  let raf = 0, last = 0;

  const wfBox = $("#wf-diagram");
  const edgeEls = {};
  const nodeEls = {};
  let tokEl = null;

  function dispatch(name, ev) {
    const s = stores[name], prev = s.state;
    s.state = next(prev, ev);
    if (s.state.i !== prev.i || s.state.script !== prev.script) s.age = 0;
    if (ev.type === "play" && s.state.i < 0) s.age = STEP_MS;
    render(name);
    ensureLoop();
  }

  function needLoop() {
    if (document.hidden) return false;
    const wf = vis.workflow && (stores.wf.state.playing || (!reduced && stores.wf.age < TRAVEL));
    const sim = (vis.simulation || vis.showcase) && stores.sim.state.playing;
    return wf || sim || (!reduced && vis.hero);
  }
  function ensureLoop() {
    if (raf || !needLoop()) return;
    last = 0;
    raf = requestAnimationFrame(frame);
  }
  function frame(t) {
    raf = -1;
    const dt = last ? Math.min(t - last, 100) : 0;
    last = t;
    [["wf", vis.workflow], ["sim", vis.simulation || vis.showcase]].forEach((p) => {
      const s = stores[p[0]];
      if (!p[1]) return;
      if (s.state.playing || s.age < TRAVEL) s.age += dt;
      if (s.state.playing && s.age >= STEP_MS) dispatch(p[0], { type: "tick" });
      else if (p[0] === "wf") paintToken();
    });
    if (!reduced && vis.hero) { easePointer(); pulse = (pulse + dt / 1000 * 0.07) % 1; drawSky(dt); }
    raf = needLoop() ? requestAnimationFrame(frame) : 0;
  }

  /* ---------- Workflow diagram: nodes are real buttons over an SVG of edges ---------- */

  // Edges stop at the node's elliptical border (half width hw, half height hh, in viewBox units) plus a small gap.
  function edgePath(a, b, bow, hw, hh) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy), ux = dx / L, uy = dy / L;
    const R = 1 / Math.hypot(ux / hw, uy / hh) + 4;
    const f = (n) => n.toFixed(1);
    return "M" + f(a[0] + ux * R) + " " + f(a[1] + uy * R) + "Q" + f((a[0] + b[0]) / 2 - uy * bow * L) + " " + f((a[1] + b[1]) / 2 + ux * bow * L) + " " + f(b[0] - ux * R) + " " + f(b[1] - uy * R);
  }

  function buildDiagram() {
    const s = stores.wf, key = s.state.script, g = GRAPH[key];
    const roles = Object.keys(g.wide).filter((k) => k !== "vb");
    let svg = '<defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="#8c9bbd"/></marker>' +
      '<marker id="ahr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="#a99dff"/></marker></defs>';
    g.edges.forEach((e) => {
      const pr = e.split(":"), ab = pr[0].split(">"), a = ab[0], b = ab[1];
      const bow = pr[1] ? 0.5 : g.edges.includes(b + ">" + a) ? 0.2 : 0.08;
      svg += '<path class="edge" data-edge="' + e + '"' + (pr[1] ? ' data-rework="true"' : "") +
        ' data-d-wide="' + edgePath(g.wide[a], g.wide[b], bow, 52, 38) + '" data-d-narrow="' + edgePath(g.narrow[a], g.narrow[b], bow, 36, 30) + '"/>';
      if (pr[1]) svg += '<text class="edge-label" data-for="' + e + '">rework</text>';
    });
    svg += '<g class="tok" opacity="0"><circle r="7"/><polygon points="0,-10 9,-3 6,9 -7,7 -10,-4"/><text y="-16"></text></g>';
    wfBox.innerHTML = '<svg class="wf-svg" aria-hidden="true" focusable="false">' + svg + "</svg>" +
      roles.map((r) => '<button type="button" class="node" aria-controls="role-panel" data-role="' + r + '" aria-pressed="false" data-state="idle"><span class="nl">' + LABEL[r] + '</span><span class="nv"></span></button>').join("");
    Object.keys(edgeEls).forEach((k) => delete edgeEls[k]);
    Object.keys(nodeEls).forEach((k) => delete nodeEls[k]);
    $$(".edge", wfBox).forEach((el) => { edgeEls[el.dataset.edge] = { el, len: 0 }; });
    $$(".node", wfBox).forEach((el) => { nodeEls[el.dataset.role] = el; });
    tokEl = $(".tok", wfBox);
    s.built = key;
    layoutDiagram();
  }

  function layoutDiagram() {
    const key = stores.wf.state.script, g = GRAPH[key], wide = wideMq.matches, L = wide ? g.wide : g.narrow;
    wfBox.dataset.layout = wide ? "wide" : "narrow";
    wfBox.style.aspectRatio = L.vb[0] + " / " + L.vb[1];
    $(".wf-svg", wfBox).setAttribute("viewBox", "0 0 " + L.vb[0] + " " + L.vb[1]);
    Object.keys(edgeEls).forEach((k) => {
      const e = edgeEls[k];
      e.el.setAttribute("d", e.el.getAttribute(wide ? "data-d-wide" : "data-d-narrow"));
      e.len = e.el.getTotalLength();
    });
    $$(".edge-label", wfBox).forEach((t) => {
      const e = edgeEls[t.dataset.for], p = e.el.getPointAtLength(e.len / 2);
      t.setAttribute("x", p.x.toFixed(1)); t.setAttribute("y", (p.y - 8).toFixed(1));
    });
    Object.keys(nodeEls).forEach((r) => {
      nodeEls[r].style.left = (L[r][0] / L.vb[0] * 100) + "%";
      nodeEls[r].style.top = (L[r][1] / L.vb[1] * 100) + "%";
    });
    paintToken();
  }

  const ease = (p) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2);

  function paintToken() {
    const s = stores.wf, v = s.state;
    if (!tokEl || s.built !== v.script) return;
    if (v.i < 0) { tokEl.setAttribute("opacity", "0"); return; }
    const steps = SCRIPTS[v.script].steps, step = steps[v.i], key = edgeKey(steps, v.i);
    const p = reduced ? 1 : Math.min(s.age / TRAVEL, 1);
    let x, y;
    if (key) {
      const e = edgeEls[key], pt = e.el.getPointAtLength(e.len * 0.92 * ease(p));
      x = pt.x; y = pt.y;
    } else {
      const L = GRAPH[v.script][wideMq.matches ? "wide" : "narrow"];
      x = L[step.role][0]; y = L[step.role][1] + (wideMq.matches ? 62 : 52);
    }
    tokEl.setAttribute("opacity", "1");
    tokEl.setAttribute("transform", "translate(" + x.toFixed(1) + " " + y.toFixed(1) + ")");
    tokEl.dataset.kind = step.shard ? "shard" : "artifact";
    // Put the label on the side of the token that faces away from the destination node, so it never covers that node's name.
    const C = GRAPH[v.script][wideMq.matches ? "wide" : "narrow"][step.role], lx = x - C[0], ly = y - C[1], ll = Math.hypot(lx, ly) || 1;
    const lab = $("text", tokEl);
    lab.textContent = step.short;
    lab.setAttribute("x", (lx / ll * 30).toFixed(1)); lab.setAttribute("y", (ly / ll * 22 + 4).toFixed(1));
    const arrived = p >= 1, gate = step.role === GATE[v.script] || step.role === "verifier";
    Object.keys(nodeEls).forEach((r) => {
      const lit = String(arrived && gate && r === step.role);
      if (nodeEls[r].dataset.lit !== lit) nodeEls[r].dataset.lit = lit;
      const verdict = arrived && r === step.role && step.verify ? step.verify.toUpperCase() : "";
      const nv = $(".nv", nodeEls[r]);
      if (nv.textContent !== verdict) nv.textContent = verdict;
    });
  }

  /* ---------- Render: the only place that writes state-driven DOM ---------- */

  const setText = (el, t) => { if (el && el.textContent !== t) el.textContent = t; };
  const lc = (t) => t.charAt(0).toLowerCase() + t.slice(1);

  function narrate(box, s, store, steps) {
    if (store.logScript !== s.script || s.i < store.logged) { box.textContent = ""; store.logged = -1; }
    store.logScript = s.script;
    for (let j = store.logged + 1; j <= s.i; j++) {
      const li = document.createElement("li");
      li.textContent = "Step " + (j + 1) + " of " + steps.length + ": " + steps[j].action + " " + steps[j].result;
      box.appendChild(li);
    }
    store.logged = s.i;
    while (box.children.length > 30) box.removeChild(box.firstChild);
    box.scrollTop = box.scrollHeight;
  }

  function markList(ol, i) {
    $$("li", ol).forEach((li, j) => {
      if (j === i) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      li.dataset.state = j < i ? "done" : j === i ? "active" : "todo";
    });
  }

  function laneStatus(steps, i, lane) {
    let at = -1;
    for (let j = 0; j <= i; j++) if (steps[j].who.includes(lane)) at = j;
    if (at < 0) return "waiting";
    const v = (steps[at].status && steps[at].status[lane]) || "working";
    return at === i ? v : v === "working" ? "done" : v;
  }

  function renderWf() {
    const s = stores.wf, v = s.state, steps = SCRIPTS[v.script].steps, n = steps.length;
    if (s.built !== v.script) buildDiagram();
    const cur = v.i >= 0 ? steps[v.i] : null;
    $$("button[data-line]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.line === v.script)));
    $$('[data-target="wf"][data-act="play"]').forEach((b) => b.setAttribute("aria-pressed", String(v.playing)));
    $("#wf").dataset.playing = String(v.playing);
    $("#wf").dataset.done = String(v.done);
    setText($("#wf-status"), cur ? "Step " + (v.i + 1) + " of " + n + ". " + LABEL[cur.role] + ": " + cur.title + (cur.verify ? ". Result: " + cur.verify.toUpperCase() + "." : ".") : "Ready. Press Play or Step to follow one illustrative run.");
    $("#wf-progress").max = n; $("#wf-progress").value = v.i + 1;
    $("#wf-line-name").textContent = SCRIPTS[v.script].name;
    $$("#wf-steps ol[data-script]").forEach((ol) => { ol.hidden = ol.dataset.script !== v.script; if (!ol.hidden) markList(ol, v.i); });
    const seen = {};
    steps.forEach((x, j) => { if (j <= v.i) seen[x.role] = true; });
    Object.keys(nodeEls).forEach((r) => {
      const b = nodeEls[r];
      b.dataset.state = cur && cur.role === r ? "active" : seen[r] ? "seen" : "idle";
      b.setAttribute("aria-pressed", String(v.selectedRole === r));
      if (cur && cur.role === r) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    $$(".edge", wfBox).forEach((e) => {
      const key = cur ? edgeKey(steps, v.i) : null;
      const used = steps.some((x, j) => j > 0 && j <= v.i && edgeKey(steps, j) === e.dataset.edge);
      e.dataset.state = e.dataset.edge === key ? "active" : used ? "seen" : "idle";
    });
    const shown = v.selectedRole || (cur && cur.role);
    $$("#role-panel .rolecard").forEach((c) => { c.hidden = !(c.dataset.line === v.script && c.dataset.role === shown); });
    $("#role-hint").hidden = !!shown;
    setText($("#role-follow"), v.selectedRole ? "Pinned. Select the role again to follow the run." : cur ? "Following the active step." : "");
    narrate($("#wf-narr"), v, s, steps);
    paintToken();
  }

  function renderSim() {
    const s = stores.sim, v = s.state, steps = SCRIPTS.sim.steps, n = steps.length;
    const cur = v.i >= 0 ? steps[v.i] : null, prev = v.i > 0 ? steps[v.i - 1] : null;
    $$('[data-target="sim"][data-act="play"]').forEach((b) => b.setAttribute("aria-pressed", String(v.playing)));
    $("#sim").dataset.playing = String(v.playing);
    $("#show").dataset.playing = String(v.playing);
    $$("#sim-progress, #show-progress").forEach((p) => { p.max = n; p.value = v.i + 1; });
    setText($("#sim-role"), cur ? cur.label || LABEL[cur.role] : "Waiting to start");
    setText($("#sim-stage"), cur ? cur.stage : "No stage yet");
    setText($("#sim-task"), cur ? cur.title : "Add a discount option to a receipt calculator");
    const xfer = cur ? cur.artifact + (prev ? ", " + (prev.label || LABEL[prev.role]) + " to " + (cur.label || LABEL[cur.role]) : ", entering the system") : "Nothing is moving yet";
    setText($("#sim-transfer"), xfer); setText($("#show-transfer"), xfer);
    setText($("#sim-count"), "Step " + (v.i + 1) + " of " + n);
    markList($("#sim-steps"), v.i);
    LANES.forEach((l) => {
      const status = laneStatus(steps, v.i, l.id), at = cur && cur.who.includes(l.id);
      $$('[data-lane="' + l.id + '"]').forEach((el) => {
        el.dataset.state = status.toLowerCase();
        setText($("[data-status]", el), status);
        const note = $("[data-note]", el); if (note) setText(note, at ? cur.title : "");
      });
    });
    const vl = $("#sim-verify");
    vl.textContent = "";
    steps.forEach((x, j) => {
      if (j > v.i || !x.verify) return;
      const li = document.createElement("li");
      li.dataset.verdict = x.verify;
      const b = document.createElement("b");
      b.textContent = (x.label || LABEL[x.role]) + ": " + x.verify.toUpperCase();
      li.appendChild(b);
      li.appendChild(document.createTextNode(" " + (x.reason && x.verify === "fail" ? x.reason : x.result.replace(/^(PASS|FAIL): /, ""))));
      vl.appendChild(li);
    });
    if (!vl.children.length) { const li = document.createElement("li"); li.textContent = "No verification has run yet."; li.dataset.verdict = "none"; vl.appendChild(li); }
    const lines = [];
    steps.forEach((x, j) => { if (j <= v.i) x.log.forEach((t) => lines.push(t)); });
    const log = $("#show-log");
    setText(log, lines.length ? lines.join("\n") : "waiting for a task");
    log.scrollTop = log.scrollHeight;
    narrate($("#sim-narr"), v, s, steps);
  }

  function renderArch() {
    $$(".arch-node").forEach((b) => b.setAttribute("aria-expanded", String(ui.arch === b.dataset.arch)));
    $$(".arch-detail").forEach((d) => { d.hidden = d.dataset.arch !== ui.arch; });
    const rel = ui.arch ? ($('.arch-node[data-arch="' + ui.arch + '"]').dataset.related || "").split(" ") : [];
    $$(".arch-node").forEach((b) => { b.dataset.rel = String(rel.includes(b.dataset.arch)); });
    $("#arch-hint").hidden = !!ui.arch;
  }

  function render(name) {
    if (name === "wf") renderWf(); else if (name === "sim") renderSim();
  }

  /* ---------- Hero canvas: stars, faint constellation lines and one pulse along the role chain ---------- */

  const cv = $("#sky"), ctx = cv.getContext("2d");
  let W = 0, H = 0, stars = [], tx = 0, ty = 0, gx = 0, gy = 0, pulse = 0.34;
  const HERO_WIDE = window.matchMedia("(min-width: 1120px)");
  let copyR = 0;
  const NAMES = ["Owner", "Planner", "Manager", "Workers", "Tester", "Reviewer"];

  function rng(seed) { return () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

  function sizeSky() {
    const r = cv.parentElement.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = Math.max(1, r.width); H = Math.max(1, r.height);
    copyR = $(".hero-copy").getBoundingClientRect().right - r.left;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const rand = rng(7), n = Math.max(60, Math.min(140, Math.round(W * H / 9000)));
    stars = Array.from({ length: n }, () => ({ x: rand() * W, y: rand() * H, z: 0.2 + rand() * 0.8, r: 0.4 + rand() * 1.1 }));
    drawSky(0);
  }

  function chain() {
    // Wide: start the chain right of the measured copy so labels never sit on the text.
    const wide = HERO_WIDE.matches, x0 = wide ? Math.max(W * 0.56, copyR + 48) : W * 0.1, x1 = wide ? W * 0.93 : W * 0.9;
    const yc = wide ? H * 0.5 : H - 150, amp = wide ? H * 0.11 : 20;
    return NAMES.map((name, k) => ({ name, x: x0 + (x1 - x0) * k / 5, y: yc + Math.sin(k * 1.25 + 0.4) * amp, below: Math.sin(k * 1.25 + 0.4) >= 0 }));
  }

  function drawSky(dt) {
    ctx.clearRect(0, 0, W, H);
    stars.forEach((s) => {
      if (dt) { s.x += s.z * 7 * dt / 1000; if (s.x > W + 4) s.x = -4; }
      s.px = s.x + gx * 16 * s.z; s.py = s.y + gy * 11 * s.z;
    });
    ctx.lineWidth = 1;
    for (let a = 0; a < stars.length; a++) for (let b = a + 1; b < stars.length; b++) {
      const dx = stars[a].px - stars[b].px, dy = stars[a].py - stars[b].py, d2 = dx * dx + dy * dy;
      if (d2 < 10000) { ctx.strokeStyle = "rgba(140,170,230," + ((1 - Math.sqrt(d2) / 100) * 0.16).toFixed(3) + ")"; ctx.beginPath(); ctx.moveTo(stars[a].px, stars[a].py); ctx.lineTo(stars[b].px, stars[b].py); ctx.stroke(); }
    }
    stars.forEach((s) => { ctx.fillStyle = "rgba(225,235,255," + (0.25 + 0.55 * s.z).toFixed(2) + ")"; ctx.beginPath(); ctx.arc(s.px, s.py, s.r, 0, 6.2832); ctx.fill(); });
    const pts = chain(), t = pulse * 5;
    ctx.strokeStyle = "rgba(63,224,255,0.34)"; ctx.lineWidth = 1.2; ctx.beginPath();
    pts.forEach((p, k) => (k ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y))); ctx.stroke();
    ctx.setLineDash([4, 6]); ctx.strokeStyle = "rgba(155,140,255,0.4)"; ctx.beginPath();
    ctx.moveTo(pts[5].x, pts[5].y); ctx.quadraticCurveTo((pts[0].x + pts[5].x) / 2, Math.max(pts[0].y, pts[5].y) + H * 0.2, pts[0].x, pts[0].y); ctx.stroke(); ctx.setLineDash([]);
    ctx.font = "500 12px 'Hanken Grotesk', system-ui, sans-serif"; ctx.textAlign = "center";
    pts.forEach((p, k) => {
      const near = Math.max(0, 1 - Math.abs(k - t));
      ctx.fillStyle = "rgba(11,16,32,0.9)"; ctx.strokeStyle = "rgba(63,224,255," + (0.45 + 0.5 * near).toFixed(2) + ")"; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.arc(p.x, p.y, 7 + 3 * near, 0, 6.2832); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "rgba(233,238,248," + (0.72 + 0.28 * near).toFixed(2) + ")";
      ctx.fillText(p.name, p.x, p.y + (p.below ? 26 : -18));
    });
    const k = Math.min(4, Math.floor(t)), f = t - k, px = pts[k].x + (pts[k + 1].x - pts[k].x) * f, py = pts[k].y + (pts[k + 1].y - pts[k].y) * f;
    const g = ctx.createRadialGradient(px, py, 0, px, py, 16);
    g.addColorStop(0, "rgba(120,235,255,0.95)"); g.addColorStop(1, "rgba(63,224,255,0)");
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(px, py, 16, 0, 6.2832); ctx.fill();
  }

  function easePointer() { gx += (tx - gx) * 0.05; gy += (ty - gy) * 0.05; }

  /* ---------- Static-content wiring, architecture, selftest ---------- */

  function runSelftest() {
    const out = $("#selftest"), res = [];
    const t = (name, ok) => res.push((ok ? "PASS  " : "FAIL  ") + name);
    const verr = validate(SCRIPTS);
    t("validate(SCRIPTS) reports no errors" + (verr.length ? ": " + verr.join("; ") : ""), verr.length === 0);
    Object.keys(SCRIPTS).forEach((k) => {
      const n = SCRIPTS[k].steps.length;
      let s = init(k);
      for (let q = 0; q < n; q++) s = next(s, { type: "step" });
      t(k + ": stepping " + n + " times ends done at the last step", s.done && s.i === n - 1 && !s.playing);
      t(k + ": stepping past the end stays terminal", JSON.stringify(next(s, { type: "step" })) === JSON.stringify(s));
      t(k + ": restart equals the initial state", JSON.stringify(next(s, { type: "restart" })) === JSON.stringify(init(k)));
      const steps = SCRIPTS[k].steps, f = steps.findIndex((x) => x.verify === "fail");
      const w = steps.findIndex((x, q) => q > f && x.role === "worker"), p = steps.findIndex((x, q) => q > f && x.verify === "pass");
      t(k + ": fail, then a fresh Worker, then pass (" + f + ", " + w + ", " + p + ")", f >= 0 && w > f && p > w);
      let g = next(init(k), { type: "play" });
      for (let q = 0; q < n + 3; q++) g = next(g, { type: "tick" });
      t(k + ": ticking while playing reaches done and stops playing", g.done && !g.playing && g.i === n - 1);
      t(k + ": play at done starts over", next(g, { type: "play" }).i === -1 && next(g, { type: "play" }).playing);
    });
    let a = next(init("v1"), { type: "play" });
    a = next(a, { type: "tick" });
    t("pause stops ticking without changing the step", next(next(a, { type: "pause" }), { type: "tick" }).i === a.i);
    t("step pauses a running play", next(a, { type: "step" }).playing === false && next(a, { type: "step" }).i === a.i + 1);
    const sel = next(a, { type: "selectRole", role: "tester" });
    t("selecting a role keeps the step and play state", sel.i === a.i && sel.playing === a.playing && sel.selectedRole === "tester");
    t("selecting the same role again clears it", next(sel, { type: "selectRole", role: "tester" }).selectedRole === null);
    t("switching the line resets to the initial state", JSON.stringify(next(a, { type: "setScript", script: "x2" })) === JSON.stringify(init("x2")));
    const btns = $$("button");
    t("every button has an accessible name (" + btns.length + ")", btns.every((b) => (b.getAttribute("aria-label") || b.textContent).trim().length > 0));
    const words = $$('#wf [data-act]').map((b) => b.textContent.trim());
    t("workflow exposes Play, Pause, Restart and Step", ["Play", "Pause", "Restart", "Step"].every((w2) => words.includes(w2)));
    t("every nav link targets an existing id", $$("nav a[href^='#']").every((a2) => $(a2.getAttribute("href"))));
    t("no link or source points at an external origin", $$("[href],[src]").every((e) => !/^https?:/i.test(e.getAttribute("href") || e.getAttribute("src") || "")));
    Object.keys(SCRIPTS).forEach((k) => {
      const ol = $('ol[data-script="' + k + '"]'), steps = SCRIPTS[k].steps;
      const ok = ol && $$("li", ol).length === steps.length && $$("li", ol).every((li, j) => li.textContent.replace(/\s+/g, " ").trim() === (steps[j].label || LABEL[steps[j].role]) + " " + steps[j].title);
      t(k + ": static step list matches the data titles", !!ok);
    });
    t("the simulation label is visible in the simulation and the showcase", /simulation: scripted example/i.test($("#sim .sim-badge").textContent) && /simulation: scripted example/i.test($("#show .sim-badge").textContent));
    const simText = JSON.stringify(SCRIPTS.sim);
    t("simulation data has no timings, token counts or costs", !/\b\d+\s*(ms|sec|seconds|minutes|tokens)\b|\$\d/i.test(simText));
    t("every role node is a button with aria-pressed", $$(".node").length > 0 && $$(".node").every((b) => b.tagName === "BUTTON" && b.hasAttribute("aria-pressed")));
    out.textContent = res.join("\n") + "\n\n" + res.filter((l) => l.startsWith("PASS")).length + " passed, " + res.filter((l) => l.startsWith("FAIL")).length + " failed";
    out.dataset.result = res.some((l) => l.startsWith("FAIL")) ? "fail" : "pass";
  }
  function syncSelftest() {
    const on = location.hash === "#selftest";
    $("#selftest").hidden = !on;
    if (on) runSelftest();
  }

  /* ---------- Boot ---------- */

  const problems = validate(SCRIPTS);
  if (problems.length) {
    const b = document.createElement("div");
    b.className = "data-error"; b.setAttribute("role", "alert");
    b.textContent = "Page data failed its own check: " + problems.join("; ");
    $("main").prepend(b);
  } else {
    buildDiagram();
    render("wf"); render("sim"); renderArch();
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || problems.length) return;
    if (b.dataset.act) dispatch(b.dataset.target, { type: b.dataset.act });
    else if (b.dataset.line) dispatch("wf", { type: "setScript", script: b.dataset.line });
    else if (b.dataset.role) dispatch("wf", { type: "selectRole", role: b.dataset.role });
    else if (b.dataset.arch) { ui.arch = ui.arch === b.dataset.arch ? null : b.dataset.arch; renderArch(); }
  });

  wideMq.addEventListener("change", () => { if (stores.wf.built) layoutDiagram(); });
  mq.addEventListener("change", () => { reduced = mq.matches; if (reduced) drawSky(0); renderWf(); ensureLoop(); });
  document.addEventListener("visibilitychange", ensureLoop);
  window.addEventListener("hashchange", syncSelftest);
  let rt = 0;
  window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(sizeSky, 150); });

  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((es) => { es.forEach((en) => { vis[en.target.id] = en.isIntersecting; }); ensureLoop(); });
    Object.keys(vis).forEach((id) => io.observe(document.getElementById(id)));
    const ro = new IntersectionObserver((es) => es.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("in"); ro.unobserve(en.target); } }), { threshold: 0.15 });
    $$("[data-reveal]").forEach((el) => ro.observe(el));
  } else {
    Object.keys(vis).forEach((id) => { vis[id] = true; });
    $$("[data-reveal]").forEach((el) => el.classList.add("in"));
  }

  $("#hero").addEventListener("pointermove", (e) => {
    if (reduced || e.pointerType !== "mouse") return;
    tx = (e.clientX / window.innerWidth - 0.5) * 2; ty = (e.clientY / window.innerHeight - 0.5) * 2;
  });
  $$("[data-magnetic]").forEach((el) => {
    el.addEventListener("pointermove", (e) => {
      if (reduced || e.pointerType !== "mouse") return;
      const r = el.getBoundingClientRect();
      el.style.transform = "translate(" + ((e.clientX - r.left - r.width / 2) * 0.16).toFixed(1) + "px," + ((e.clientY - r.top - r.height / 2) * 0.22).toFixed(1) + "px)";
    });
    el.addEventListener("pointerleave", () => { el.style.transform = ""; });
  });
  $$("[data-glow]").forEach((el) => {
    el.addEventListener("pointermove", (e) => {
      if (reduced || e.pointerType !== "mouse") return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", (e.clientX - r.left).toFixed(0) + "px"); el.style.setProperty("--my", (e.clientY - r.top).toFixed(0) + "px");
    });
  });

  sizeSky();
  syncSelftest();
  ensureLoop();
})();
