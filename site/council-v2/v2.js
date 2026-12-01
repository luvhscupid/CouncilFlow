/* CouncilFlow v2 page. Illustrative only: nothing here reads a real run. */
(() => {
  "use strict";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (s, el = document) => el.querySelector(s);
  const NS = "http://www.w3.org/2000/svg";
  const svgEl = (tag, attrs = {}, parent) => {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /* ---------- roles ---------- */
  const GLYPH = {
    owner: "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6",
    planner: "M5 7h14M5 12h10M5 17h6",
    hub: "M9.5 12a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M12 3v6M12 15v6M3 12h6M15 12h6",
    worker: "M9 7l-5 5 5 5M15 7l5 5-5 5",
    tester: "M4.5 4.5h15v15h-15zM8.5 12l2.5 2.5 4.5-5",
    reviewer: "M2.5 12s3.8-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.8 6.5-9.5 6.5S2.5 12 2.5 12zM12 9.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5",
    verifier: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-5",
  };

  const ROLES = {
    v1: {
      owner: { name: "Owner", color: "var(--owner)", glyph: "owner", sub: "you",
        sum: "Sets the objective and keeps authority over scope.",
        does: ["Defines the objective and the paths changes may touch", "States what observable acceptance looks like", "Decides new scope and real approvals when asked", "Receives the result in plain language"],
        gets: "Concise results, and an approval request only when a real decision is needed",
        makes: "The objective, approved paths and acceptance",
        never: "approves routine in-scope repairs; those need no repeated sign-off" },
      planner: { name: "Planner", color: "var(--planner)", glyph: "planner",
        sum: "Turns the objective into a plan the Manager can dispatch.",
        does: ["Reads the bounded context the Manager supplies, and may add cited read-only research", "Decomposes the work into tasks with dependencies", "Writes acceptance criteria for each task", "Answers readiness: only a READY plan is dispatchable", "Runs the final check against the original acceptance"],
        gets: "The objective and verified project context",
        makes: "A plan with criteria and optional model hints; later a plan.check",
        never: "edits files or coordinates execution" },
      manager: { name: "Manager", color: "var(--manager)", glyph: "hub", sub: "parent session",
        sum: "Coordinates every hand-off and writes no application code.",
        does: ["Validates each packet before dispatch and each report on receipt", "Assigns job.assign packets to fresh Workers", "Treats a task's model hint as advice and records the choice", "Dispatches the Tester and the Reviewer", "Records the decision: accept, reject, rework or escalate", "Is the only role that reports to the Owner"],
        gets: "The plan, Worker reports, test and review evidence",
        makes: "Assignments, decisions, progress for the Planner, the Owner's summary",
        never: "implements the change it coordinates" },
      worker: { name: "Workers", color: "var(--worker)", glyph: "worker", sats: true,
        sum: "Fresh instances that each implement one bounded task.",
        does: ["Implement only the assigned task inside approved paths", "Follow the Planner's instructions, copied exactly", "Run developer checks", "Return a job.report with the candidate and changed files, then stop editing", "Run in parallel only in authorized, isolated workspaces"],
        gets: "One job.assign packet",
        makes: "A candidate change and a job.report",
        never: "approves its own work" },
      tester: { name: "Tester", color: "var(--tester)", glyph: "tester",
        sum: "Fresh and separate. Runs the original acceptance on the exact candidate.",
        does: ["Executes the approved verification strategy", "Records executable, arguments, working directory, exit code and stdout SHA-256 per command", "Reports failures with their evidence", "Links each result to a criterion ID"],
        gets: "The exact candidate and the original acceptance",
        makes: "Test evidence per criterion",
        never: "repairs the product or approves the test oracle" },
      reviewer: { name: "Reviewer", color: "var(--reviewer)", glyph: "reviewer",
        sum: "Compares plan, candidate and evidence, and reruns the command itself.",
        does: ["Compares the frozen plan and criteria with the Worker's candidate", "Reruns the Tester's declared executable without a shell alias", "Hashes the new output and compares it with the Tester's", "Keeps both results on a mismatch and fails the review"],
        gets: "The frozen plan, the candidate and the Tester's exact command record",
        makes: "A review with both results and their evidence",
        never: "implements, changes criteria, or repeats the Worker's conclusions" },
    },
    v2: {
      owner: { name: "Owner", color: "var(--owner)", glyph: "owner", sub: "you",
        sum: "Starts a run and receives a verified result or an escalation.",
        does: ["Gives the Lead an ordinary coding task", "Receives the run's outcome: verified, or escalated after three failed attempts", "Decides what happens after an escalation"],
        gets: "end verified with its evidence, or an escalation",
        makes: "/councilflow:flow <task>",
        never: "has to trust a claim; completion is derived from the run directory" },
      lead: { name: "Lead", color: "var(--manager)", glyph: "hub", sub: "main session",
        sum: "Pins the criteria, dispatches every role and refuses completion without evidence.",
        does: ["Pins acceptance criteria as SHA-256 in baseline.json", "Classifies the task and runs the infrastructure preflight", "Resolves each role's mandatory skill bundle", "Runs the command check and the mutation check", "Dispatches the Verifier with a one-time nonce", "Ends the run verified only when every gate passes"],
        gets: "The task, the packet draft, Worker reports, Verifier verdicts",
        makes: "The pin, packets, dispatches, and end verified or an escalation",
        never: "implements when it delegates, or lets a Worker or Verifier choose capabilities" },
      planner: { name: "Planner", color: "var(--planner)", glyph: "planner", sub: "when required",
        sum: "Decomposes, finds risks and drafts the Worker packet.",
        does: ["Decomposes the task and lists risks", "Writes one execution-ready packet draft", "Recommends a model tier", "Is skipped only by the size gate: every criterion has a command and at most three files", "Has an ADHD variant that explores divergent approaches when a fixed rule fires"],
        gets: "The Lead's task definition and pinned criteria",
        makes: "A packet draft and a model recommendation",
        never: "implements; it is read-only" },
      worker: { name: "Worker", color: "var(--worker)", glyph: "worker", sub: "fresh per attempt",
        sum: "Implements the pinned criteria without changing them.",
        does: ["Starts fresh on every attempt", "Applies its category's preloaded methodology bundle", "Implements the packet and runs its tests", "Returns a short JSON report"],
        gets: "One packet that matches the pin",
        makes: "The change and a report",
        never: "issues a verdict, approves itself or claims skills were loaded; check-report rejects those fields" },
      verifier: { name: "Verifier", color: "var(--tester)", glyph: "verifier", sub: "independent",
        sum: "Judges independently with real evidence and returns PASS or a structured FAIL.",
        does: ["Reruns the criterion commands and inspects the change", "Records, per command, whether it would fail if the criterion were unmet", "Cannot pass a criterion whose command it judged meaningless", "Echoes the dispatch nonce in its verdict", "Adds rendered browser evidence on frontend tasks"],
        gets: "The packet, report, check and mutation results, and a nonce",
        makes: "A nonce-bound verdict",
        never: "edits code. It has Bash, so this is an instruction, not a sandbox" },
    },
  };

  const MODELS = {
    v1: {
      center: "manager",
      ring: [["owner", 180], ["planner", 252], ["worker", 324], ["tester", 36], ["reviewer", 108]],
      steps: [
        { f: "owner", t: "planner", art: "Objective", cap: "The Owner states the goal, the approved paths and what acceptance looks like." },
        { f: "planner", t: "manager", art: "READY plan", cap: "Tasks, dependencies and acceptance criteria. Only a READY plan can be dispatched." },
        { f: "manager", t: "worker", art: "job.assign", cap: "A validated packet goes to a fresh Worker, with the Planner's instructions copied exactly." },
        { f: "worker", t: "tester", art: "job.report and candidate", cap: "The Worker reports its candidate and stops editing. The Manager validates the report and dispatches a fresh Tester." },
        { f: "tester", t: "manager", art: "Failed check", fail: true, cap: "One criterion fails. The Tester records command, exit code and output hash, and repairs nothing." },
        { f: "manager", t: "worker", art: "Rework decision", fail: true, bend: -1, cap: "The same criteria plus the failure evidence go to a fresh Worker attempt." },
        { f: "worker", t: "tester", art: "New candidate", cap: "The second attempt is tested again from the original acceptance." },
        { f: "tester", t: "reviewer", art: "Test evidence", cap: "Executable, arguments, working directory, exit code and stdout SHA-256 for each command." },
        { f: "reviewer", t: "manager", art: "Review", cap: "The Reviewer reruns the same command itself and compares both results with the frozen plan." },
        { f: "manager", t: "planner", art: "plan.progress", cap: "Verified progress goes back to the Planner for a final check." },
        { f: "planner", t: "manager", art: "plan.check", bend: 1.9, cap: "The Planner checks the result against the original acceptance, not a rewritten checklist." },
        { f: "manager", t: "owner", art: "Result", cap: "The Manager, the only role that talks to the Owner, reports in plain language." },
      ],
    },
    v2: {
      center: "lead",
      ring: [["owner", 180], ["planner", 270], ["worker", 0], ["verifier", 90]],
      steps: [
        { f: "owner", t: "lead", art: "/councilflow:flow <task>", cap: "You give the main session an ordinary coding task." },
        { f: "lead", t: "planner", art: "Task definition", cap: "The Lead pins the criteria, classifies the task and runs preflight. The Planner runs unless the size gate skips it." },
        { f: "planner", t: "lead", art: "Packet draft", cap: "One execution-ready Worker packet plus a model recommendation." },
        { f: "lead", t: "worker", art: "Packet, attempt 1", cap: "A fresh Worker with its category's preloaded skill bundle. The packet must match the pin." },
        { f: "worker", t: "lead", art: "Report", cap: "Changed files and test output. Fields like verdict or approved are rejected." },
        { f: "lead", t: "verifier", art: "Dispatch with nonce", cap: "The Lead runs the command check and the mutation check, then dispatches the Verifier with a one-time nonce." },
        { f: "verifier", t: "lead", art: "FAIL with corrections", fail: true, cap: "A structured FAIL. A valid verdict can never be re-rolled." },
        { f: "lead", t: "worker", art: "Attempt 2 with prior_failure", fail: true, bend: -1, cap: "A fresh Worker gets the same pinned criteria and the failure. After three attempts the Lead escalates to you." },
        { f: "worker", t: "lead", art: "Report", cap: "The second attempt reports its changed files." },
        { f: "lead", t: "verifier", art: "New dispatch, new nonce", cap: "Both checks run again on the new change before the Verifier is dispatched." },
        { f: "verifier", t: "lead", art: "PASS", cap: "Commands rerun and judged meaningful. The verdict echoes the nonce." },
        { f: "lead", t: "owner", art: "end verified", cap: "Completion is derived from the run directory: pin, attempts, checks, nonce-bound PASS, bundles and model evidence." },
      ],
    },
  };

  /* ---------- ring renderer ---------- */
  const C = 320, R = 228;
  function Ring(svg, compact) {
    let model, roles, seats = {}, edges = [], packet, epoch = 0;
    const defs = `<defs>
      <linearGradient id="edgeGrad${compact ? "h" : "w"}" gradientUnits="userSpaceOnUse" x1="60" y1="60" x2="580" y2="580"><stop offset="0" stop-color="#9d8fff"/><stop offset="1" stop-color="#63e3ee"/></linearGradient>
      <filter id="glow${compact ? "h" : "w"}" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    </defs>`;
    const pos = (id) => seats[id].p;

    function build(version) {
      epoch++;
      model = MODELS[version];
      roles = ROLES[version];
      seats = {};
      svg.innerHTML = defs;
      svgEl("circle", { cx: C, cy: C, r: R, class: "ring-guide" }, svg);
      svgEl("circle", { cx: C, cy: C, r: R - 70, class: "ring-guide-2" }, svg);
      svgEl("circle", { cx: C, cy: C, r: R + 52, class: "ring-guide-2" }, svg);
      const eLayer = svgEl("g", {}, svg);
      const sLayer = svgEl("g", {}, svg);
      const place = (id, p, big) => {
        const role = roles[id];
        const g = svgEl("g", { class: "seat", "data-role": id, style: `--c:${role.color}` }, sLayer);
        if (!compact) { g.setAttribute("tabindex", "0"); g.setAttribute("role", "button"); g.setAttribute("aria-label", `${role.name}: ${role.sum}`); }
        const r = big ? 46 : 34;
        svgEl("circle", { cx: p[0], cy: p[1], r: r + 8, class: "halo" }, g);
        svgEl("circle", { cx: p[0], cy: p[1], r, class: "disc" }, g);
        const s = big ? 1.5 : 1.15;
        svgEl("path", { d: GLYPH[role.glyph], class: "glyph", transform: `translate(${p[0] - 12 * s} ${p[1] - 12 * s}) scale(${s})` }, g);
        if (role.sats) {
          const a = Math.atan2(p[1] - C, p[0] - C);
          [[-0.42, "A"], [0.42, "B"]].forEach(([d, t]) => {
            const q = [p[0] + Math.cos(a + d) * 58, p[1] + Math.sin(a + d) * 58];
            svgEl("circle", { cx: q[0], cy: q[1], r: 11, class: "sat" }, g);
            svgEl("text", { x: q[0], y: q[1], class: "sat-t" }, g).textContent = t;
          });
        }
        const ly = p[1] + r + 24;
        svgEl("text", { x: p[0], y: ly, class: "lbl" }, g).textContent = role.name;
        if (role.sub && !compact) svgEl("text", { x: p[0], y: ly + 16, class: "sub" }, g).textContent = role.sub;
        seats[id] = { g, p, r };
      };
      place(model.center, [C, C], true);
      model.ring.forEach(([id, deg]) => { const a = deg * Math.PI / 180; place(id, [C + Math.cos(a) * R, C + Math.sin(a) * R]); });

      edges = model.steps.map((st) => {
        const a = pos(st.f), b = pos(st.t);
        const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;
        const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy);
        const nx = -dy / len, ny = dx / len, bend = st.bend || 1;
        let cx, cy;
        if (st.f === model.center || st.t === model.center) { cx = mx + nx * len * 0.16 * bend; cy = my + ny * len * 0.16 * bend; }
        else { cx = C + (mx - C) * 0.42 + nx * 26 * (bend - 1); cy = C + (my - C) * 0.42 + ny * 26 * (bend - 1); }
        const trim = (p, q, r) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); return [p[0] + (q[0] - p[0]) / d * (r + 6), p[1] + (q[1] - p[1]) / d * (r + 6)]; };
        const s = trim(a, [cx, cy], seats[st.f].r), e = trim(b, [cx, cy], seats[st.t].r);
        return svgEl("path", { d: `M${s[0]} ${s[1]}Q${cx} ${cy} ${e[0]} ${e[1]}`, class: "edge" + (st.fail ? " fail" : "") }, eLayer);
      });
      packet = svgEl("circle", { r: 5.5, class: "packet", filter: `url(#glow${compact ? "h" : "w"})` }, svg);
      edges.forEach((e) => e.setAttribute("data-grad", `url(#edgeGrad${compact ? "h" : "w"})`));
      return seats;
    }

    function setActive(id) {
      for (const k in seats) seats[k].g.classList.toggle("active", k === id);
    }
    function setSelected(id) {
      for (const k in seats) seats[k].g.classList.toggle("selected", k === id);
    }
    function show(idx) {
      epoch++;
      packet.style.opacity = 0;
      edges.forEach((e, i) => {
        e.classList.toggle("visited", i < idx);
        e.classList.toggle("live", i === idx);
        e.style.strokeDasharray = ""; e.style.strokeDashoffset = "";
        if (i === idx && !e.classList.contains("fail")) e.style.stroke = e.dataset.grad; else e.style.stroke = "";
      });
      setActive(idx >= 0 ? model.steps[idx].t : null);
    }
    function travel(idx, ms) {
      show(idx - 1);
      if (idx > 0) { const p = edges[idx - 1]; p.classList.remove("live"); p.classList.add("visited"); p.style.stroke = ""; }
      const my = ++epoch, e = edges[idx], L = e.getTotalLength(), st = model.steps[idx];
      setActive(st.f);
      e.classList.add("live");
      if (!st.fail) e.style.stroke = e.dataset.grad;
      e.style.strokeDasharray = `${L} ${L}`;
      return new Promise((res) => {
        const t0 = performance.now();
        const frame = (now) => {
          if (my !== epoch) return res(false);
          const k = Math.min(1, (now - t0) / ms), ease = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
          e.style.strokeDashoffset = L * (1 - ease);
          const pt = e.getPointAtLength(L * ease);
          packet.setAttribute("cx", pt.x); packet.setAttribute("cy", pt.y);
          packet.style.opacity = k < .06 ? k / .06 : k > .94 ? (1 - k) / .06 : 1;
          if (k < 1) requestAnimationFrame(frame);
          else { show(idx); res(true); }
        };
        requestAnimationFrame(frame);
      });
    }
    return { build, show, travel, setSelected, cancel: () => epoch++, get model() { return model; }, get roles() { return roles; } };
  }

  /* ---------- hero ---------- */
  function hero() {
    const h = $(".headline");
    let n = 0;
    h.querySelectorAll(".line").forEach((line) => {
      line.innerHTML = line.textContent.split(" ").map((w) => `<span class="w" style="animation-delay:${(n++ * 0.09 + 0.1).toFixed(2)}s">${esc(w)}</span>`).join(" ");
      line.setAttribute("aria-hidden", "true");
    });
    const svg = $("#hero-ring"), cap = $("#hero-caption");
    const ring = Ring(svg, true);
    ring.build("v1");
    const steps = ring.model.steps;
    if (reduce) { ring.show(-1); cap.textContent = "Owner, Planner, Manager, Workers, Tester, Reviewer"; return; }
    let visible = true, running = false;
    new IntersectionObserver(([en]) => { visible = en.isIntersecting; if (visible && !running) loop(); }, { threshold: 0.15 }).observe(svg);
    async function loop() {
      running = true;
      await sleep(900);
      while (visible) {
        for (let i = 0; i < steps.length && visible; i++) {
          cap.textContent = steps[i].art;
          await ring.travel(i, 1000);
          await sleep(420);
        }
        await sleep(1600);
        ring.show(-1);
        cap.textContent = "Objective enters the council";
        await sleep(700);
      }
      running = false;
    }
  }

  /* ---------- workflow ---------- */
  function workflow() {
    const svg = $("#wf-ring"), panel = $("#wf-panel"), scrub = $("#wf-scrub"), count = $("#wf-count");
    const playBtn = $("#wf-play"), stepBtn = $("#wf-step"), restartBtn = $("#wf-restart");
    const ring = Ring(svg, false);
    let version = "v1", idx = -1, playing = false, selected = null, run = 0;

    function setVersion(v) {
      version = v;
      document.querySelectorAll(".seg button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.version === v)));
      ring.build(v);
      pause();
      svg.querySelectorAll(".seat").forEach((g) => {
        const pick = () => { pause(); selected = g.dataset.role; ring.setSelected(selected); paint(); };
        g.addEventListener("click", pick);
        g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
      });
      scrub.innerHTML = ring.model.steps.map((s, i) => `<li><button type="button" aria-label="Step ${i + 1}: ${esc(ring.roles[s.f].name)} to ${esc(ring.roles[s.t].name)}, ${esc(s.art)}">${i + 1}</button></li>`).join("");
      scrub.querySelectorAll("button").forEach((b, i) => b.addEventListener("click", () => { pause(); idx = i; selected = null; ring.setSelected(null); ring.show(idx); paint(); }));
      idx = -1; selected = null;
      ring.show(-1);
      paint();
    }

    function paint() {
      const steps = ring.model.steps, roles = ring.roles;
      count.textContent = idx < 0 ? "Ready" : `Step ${idx + 1} of ${steps.length}`;
      scrub.querySelectorAll("button").forEach((b, i) => {
        b.className = (i < idx ? "done" : "") + (i === idx ? " on" : "") + (steps[i].fail ? " fail" : "");
        b.setAttribute("aria-current", i === idx ? "step" : "false");
      });
      stepBtn.disabled = idx >= steps.length - 1;
      const st = steps[idx];
      const roleId = selected || (st ? st.t : ring.model.center);
      const r = roles[roleId];
      let html = "";
      if (st) html += `<div class="p-step${st.fail ? " fail" : ""}"><p class="route"><b>${esc(roles[st.f].name)}</b> to <b>${esc(roles[st.t].name)}</b></p><p class="art">${esc(st.art)}</p><p class="cap">${esc(st.cap)}</p></div>`;
      html += `<div style="--c:${r.color}"><div class="p-role"><i></i><h3>${esc(r.name)}</h3></div><p class="p-sum">${esc(r.sum)}</p>
        <h4>Responsibilities</h4><ul>${r.does.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
        <div class="io"><div><h4>Receives</h4><p>${esc(r.gets)}</p></div><div><h4>Produces</h4><p>${esc(r.makes)}</p></div></div>
        <p class="never"><strong>Never</strong> ${esc(r.never)}.</p></div>`;
      if (idx < 0 && !selected) html += `<p class="hint">Press play, or select any role on the diagram.</p>`;
      panel.innerHTML = html;
    }

    function pause() {
      playing = false; run++;
      playBtn.setAttribute("aria-pressed", "false");
      playBtn.querySelector("span").textContent = "Play";
      ring.show(idx);
    }
    async function play() {
      const steps = ring.model.steps;
      if (idx >= steps.length - 1) { idx = -1; ring.show(-1); }
      playing = true; const my = ++run; selected = null; ring.setSelected(null);
      playBtn.setAttribute("aria-pressed", "true");
      playBtn.querySelector("span").textContent = "Pause";
      while (playing && my === run && idx < steps.length - 1) {
        const ok = await animateTo(idx + 1, 1250);
        if (!ok || my !== run) return;
        await sleep(reduce ? 1400 : 1100);
      }
      if (my === run) pause();
    }
    async function animateTo(i, ms) {
      idx = i; paint();
      if (reduce) { ring.show(i); return true; }
      return ring.travel(i, ms);
    }

    playBtn.addEventListener("click", () => (playing ? pause() : play()));
    stepBtn.addEventListener("click", () => { pause(); if (idx < ring.model.steps.length - 1) { selected = null; ring.setSelected(null); animateTo(idx + 1, 800); } });
    restartBtn.addEventListener("click", () => { pause(); idx = -1; selected = null; ring.setSelected(null); ring.show(-1); paint(); });
    document.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => setVersion(b.dataset.version)));
    $(".seg").addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const v = version === "v1" ? "v2" : "v1"; setVersion(v); $(`.seg [data-version="${v}"]`).focus();
    });
    setVersion("v1");
  }

  /* ---------- simulation ---------- */
  const AGENTS = [["owner", "Owner", "var(--owner)"], ["planner", "Planner", "var(--planner)"], ["manager", "Manager", "var(--manager)"], ["wa", "Worker A", "var(--worker)"], ["wb", "Worker B", "var(--worker)"], ["tester", "Tester", "var(--tester)"], ["reviewer", "Reviewer", "var(--reviewer)"]];
  const CRIT = [
    ["C1", "--discount 10 takes 10% off the subtotal: Rp 61.000 becomes Rp 54.900"],
    ["C2", "A discount below 0 or above 100 is rejected with a clear error"],
    ["C3", "Without --discount, every existing receipt total is unchanged"],
    ["C4", "Amounts stay exact Decimal; the discount rounds half-up to whole rupiah"],
  ];
  const SIM = [
    { who: "owner", label: "Owner", title: "A task enters the system", desc: "The Owner states the goal and where changes are allowed: demo/receipt/ only.",
      x: ["Owner", "Planner", "objective"], a: { owner: "working" }, c: {},
      log: ["owner|objective: add a discount option to the receipt calculator", "owner|approved paths: demo/receipt/"] },
    { who: "planner", label: "Planner", title: "Requirements and acceptance criteria", desc: "The Planner reads the calculator, splits the work in two and fixes the interface between them, so both halves can run at once in separate files.",
      x: ["Planner", "Manager", "plan.json, READY"], a: { owner: "waiting", planner: "working" }, c: { C1: "defined", C2: "defined", C3: "defined", C4: "defined" },
      log: ["planner|read receipt_calculator.py, test_receipt_calculator.py", "planner|T1  apply_discount(subtotal, percent) and the --discount flag", "planner|T2  tests for C1 to C4, written against the T1 signature", "planner|4 criteria written, readiness READY"] },
    { who: "manager", label: "Manager", title: "The plan is organized and assigned", desc: "The Manager validates the plan and sends each task to a fresh Worker in its own isolated workspace. It writes no code itself.",
      x: ["Manager", "Workers", "job.assign ×2"], a: { planner: "done", manager: "working" }, c: {},
      log: ["manager|validate plan.json  [[ok]]", "manager|job.assign T1 to worker-a, workspace a", "manager|job.assign T2 to worker-b, workspace b", "manager|model hint sonnet/medium taken as advice, choice recorded"] },
    { who: "wa", label: "Workers A and B", title: "Parallel implementation", desc: "Worker A writes apply_discount() and the flag. Worker B writes the tests. Each returns a job.report and stops editing.",
      x: ["Workers", "Manager", "job.report ×2"], a: { manager: "waiting", wa: "working", wb: "working" }, c: {},
      log: ["worker-a|edit receipt_calculator.py  +27 −2", "worker-b|edit test_receipt_calculator.py  +44", "worker-a|developer check: existing tests  [[ok]]", "worker-a|job.report  candidate 4e1c9a2", "worker-b|job.report  5 new tests"] },
    { who: "tester", label: "Tester", title: "Tested against the criteria", desc: "A fresh Tester runs the original acceptance on the combined candidate. One test fails: a 150% discount is accepted and the total goes negative.",
      x: ["Tester", "Manager", "evidence: C2 failed"], fail: true, a: { wa: "done", wb: "done", tester: "working" }, c: { C1: "pass", C2: "fail", C3: "pass", C4: "pass" },
      log: ["tester|$ python -m unittest demo.receipt.test_receipt_calculator", "tester|Ran 19 tests  {{FAILED (failures=1)}}", "tester|{{FAIL}} test_discount_out_of_range_is_rejected: total Rp -30.500", "tester|exit 1  stdout sha256 7c41…d09e", "tester|no repair attempted"] },
    { who: "manager", label: "Manager", title: "Results evaluated: rework", desc: "The Manager records a rework decision. C2 and its evidence are kept, and the criteria do not change.",
      x: ["Manager", "Worker A", "rework + failure evidence"], fail: true, a: { tester: "failed:reported a failure", manager: "working" }, c: {},
      log: ["manager|task.decision  {{rework}}  (C2 failed)", "manager|job.assign T1 attempt 2 to a fresh worker-a"] },
    { who: "wa", label: "Worker A, attempt 2", title: "A fresh attempt", desc: "A new Worker adds the missing range check. The criteria and Worker B's tests stay untouched.",
      x: ["Worker A", "Manager", "job.report"], a: { manager: "waiting", wa: "working:attempt 2" }, c: {},
      log: ["worker-a2|edit receipt_calculator.py  +5", "worker-a2|raise ValueError(\"discount must be between 0 and 100\")", "worker-a2|job.report  candidate 9b07e15"] },
    { who: "tester", label: "Tester", title: "Tested again", desc: "The same command on the new candidate. Every criterion passes.",
      x: ["Tester", "Reviewer", "command record"], a: { wa: "done", tester: "working" }, c: { C2: "pass" },
      log: ["tester|$ python -m unittest demo.receipt.test_receipt_calculator", "tester|Ran 19 tests  [[OK]]", "tester|exit 0  stdout sha256 3be1…a7f2"] },
    { who: "reviewer", label: "Reviewer", title: "A fresh perspective", desc: "The Reviewer compares the plan, the code and the evidence, then reruns the Tester's exact command itself.",
      x: ["Reviewer", "Manager", "review"], a: { tester: "done", reviewer: "working" }, c: {},
      log: ["reviewer|rerun python -m unittest demo.receipt.test_receipt_calculator, no shell alias", "reviewer|exit 0  stdout sha256 3be1…a7f2  [[matches the Tester]]", "reviewer|C4 read in code: Decimal with ROUND_HALF_UP", "reviewer|review  [[pass]]"] },
    { who: "manager", label: "Manager", title: "Accepted", desc: "Every mandatory check passed, so the Manager accepts and sends verified progress back to the Planner.",
      x: ["Manager", "Planner", "plan.progress"], a: { reviewer: "done", manager: "working" }, c: {},
      log: ["manager|task.decision  [[accept]]"] },
    { who: "planner", label: "Planner", title: "Final plan check", desc: "The Planner checks the result against the original four criteria, not a rewritten checklist.",
      x: ["Planner", "Manager", "plan.check"], a: { manager: "waiting", planner: "working:final check" }, c: {},
      log: ["planner|plan.check  C1 met, C2 met, C3 met, C4 met  [[ok]]"] },
    { who: "owner", label: "Owner", title: "The completed result", desc: "Discount option added. receipt --discount 10 gives Rp 54.900. Two files changed, one rework cycle.",
      x: ["Manager", "Owner", "summary"], a: { planner: "done", manager: "done", owner: "done:result received" }, c: {},
      log: ["manager|to owner: --discount added, 2 files changed, 1 rework cycle  [[done]]"] },
  ];
  const ROLE_COLOR = { owner: "var(--owner)", planner: "var(--planner)", manager: "var(--manager)", wa: "var(--worker)", wb: "var(--worker)", tester: "var(--tester)", reviewer: "var(--reviewer)" };
  const LOG_COLOR = { owner: "var(--owner)", planner: "var(--planner)", manager: "var(--manager)", "worker-a": "var(--worker)", "worker-a2": "var(--worker)", "worker-b": "var(--worker)", tester: "var(--tester)", reviewer: "var(--reviewer)" };

  function simulation() {
    const stepsEl = $("#sim-steps"), now = $("#sim-now"), xfer = $("#sim-transfer"), log = $("#sim-log");
    const agentsEl = $("#sim-agents"), critEl = $("#sim-criteria"), bar = $("#sim-progress"), barWrap = bar.parentElement;
    const playBtn = $("#sim-play"), stepBtn = $("#sim-step"), restartBtn = $("#sim-restart");
    let i = -1, timer = null;

    stepsEl.innerHTML = SIM.map((s, k) => `<li style="--c:${ROLE_COLOR[s.who]}"><button type="button"><span class="n">${String(k + 1).padStart(2, "0")}</span><span>${esc(s.label)}</span></button></li>`).join("");
    stepsEl.querySelectorAll("button").forEach((b, k) => b.addEventListener("click", () => { stop(); go(k, true); }));

    const lineHTML = (raw) => {
      const [who, text] = raw.split("|");
      const body = esc(text).replace(/\[\[(.+?)\]\]/g, '<span class="ok">$1</span>').replace(/\{\{(.+?)\}\}/g, '<span class="bad">$1</span>').replace(/^\$ /, '<span class="k">$</span> ');
      return `<span class="ln"><span style="color:${LOG_COLOR[who] || "var(--muted)"}">${esc(who.padEnd(10))}</span>${body}</span>`;
    };

    function go(k, jump) {
      i = k;
      const s = SIM[i];
      const agents = {}, crit = {};
      for (let j = 0; j <= i; j++) { Object.assign(agents, SIM[j].a); Object.assign(crit, SIM[j].c); }
      stepsEl.querySelectorAll("li").forEach((li, j) => { li.className = (j < i ? "done" : "") + (j === i ? " on" : "") + (j < i && SIM[j].fail ? " failed" : ""); li.querySelector("button").setAttribute("aria-current", j === i ? "step" : "false"); });
      now.style.setProperty("--c", ROLE_COLOR[s.who]);
      now.innerHTML = `<p class="who"><i></i>Step ${i + 1} of ${SIM.length}: ${esc(s.label)}</p><h3>${esc(s.title)}</h3><p>${esc(s.desc)}</p>`;
      xfer.className = "transfer" + (s.fail ? " fail" : "");
      xfer.innerHTML = `<span class="from">${esc(s.x[0])}</span><span class="wire"></span><span class="doc">${esc(s.x[2])}</span><span class="wire"></span><span class="to">${esc(s.x[1])}</span>`;
      const lines = [];
      for (let j = 0; j <= i; j++) SIM[j].log.forEach((l) => lines.push(lineHTML(l)));
      log.innerHTML = lines.join("");
      if (!jump) log.querySelectorAll(".ln").forEach((el, n, all) => { if (n < all.length - s.log.length) el.style.animation = "none"; });
      else log.querySelectorAll(".ln").forEach((el) => (el.style.animation = "none"));
      log.scrollTop = log.scrollHeight;
      agentsEl.innerHTML = AGENTS.map(([id, name, c]) => {
        const [st, note] = (agents[id] || "idle").split(":");
        return `<li class="${st}" style="--c:${c}"><i></i><span>${esc(name)}</span><span class="st">${esc(note || st)}</span></li>`;
      }).join("");
      critEl.innerHTML = CRIT.map(([id, text]) => {
        const st = crit[id] || "pending";
        const word = { pending: "waiting for plan", defined: "defined", pass: "passing", fail: "failing" }[st];
        return `<li class="${st}"><b>${id}</b><span>${esc(text)}<span class="s">${word}</span></span></li>`;
      }).join("");
      const pct = Math.round(((i + 1) / SIM.length) * 100);
      bar.style.width = pct + "%"; barWrap.setAttribute("aria-valuenow", pct);
      stepBtn.disabled = i >= SIM.length - 1;
    }
    function reset() {
      i = -1;
      stepsEl.querySelectorAll("li").forEach((li) => (li.className = ""));
      now.style.setProperty("--c", "var(--muted)");
      now.innerHTML = `<p class="who"><i></i>Waiting</p><h3>Press run to start the council</h3><p>Twelve stages, two Workers in parallel, one failed check and a second attempt.</p>`;
      xfer.innerHTML = ""; log.innerHTML = `<span class="ln"><span class="t">simulation ready. sample data only.</span></span>`;
      agentsEl.innerHTML = AGENTS.map(([, name, c]) => `<li style="--c:${c}"><i></i><span>${esc(name)}</span><span class="st">idle</span></li>`).join("");
      critEl.innerHTML = CRIT.map(([id, text]) => `<li><b>${id}</b><span>${esc(text)}<span class="s">waiting for plan</span></span></li>`).join("");
      bar.style.width = "0"; barWrap.setAttribute("aria-valuenow", 0);
      stepBtn.disabled = false;
    }
    function stop() {
      clearTimeout(timer); timer = null;
      playBtn.setAttribute("aria-pressed", "false"); playBtn.querySelector("span").textContent = i >= SIM.length - 1 ? "Run again" : i < 0 ? "Run" : "Resume";
    }
    function tick() {
      if (i >= SIM.length - 1) return stop();
      go(i + 1);
      timer = setTimeout(tick, SIM[i].fail ? 3600 : 2800);
    }
    playBtn.addEventListener("click", () => {
      if (timer) return stop();
      if (i >= SIM.length - 1) reset();
      playBtn.setAttribute("aria-pressed", "true"); playBtn.querySelector("span").textContent = "Pause";
      tick();
    });
    stepBtn.addEventListener("click", () => { stop(); if (i < SIM.length - 1) go(i + 1); stop(); });
    restartBtn.addEventListener("click", () => { stop(); reset(); stop(); });
    reset();
  }

  /* ---------- architecture ---------- */
  const ARCH = [
    { id: "objective", t: "Human objective", d: "You start a run", c: "var(--owner)", kind: "Input",
      lead: "A run starts with /councilflow:flow and an ordinary coding task.",
      pts: ["The Lead turns the task into acceptance criteria and pins them as SHA-256 in baseline.json", "Every packet and every retry must match that pin exactly", "After three failed attempts the run escalates back to you"],
      v1: "In 1.x the Owner also answers approval requests for new scope." },
    { id: "classify", t: "Classification and preflight", d: "Deterministic checks before any role", c: "var(--manager)", kind: "Lead, deterministic",
      lead: "Before any role is dispatched, the Lead classifies the task and checks the infrastructure.",
      pts: ["cf.py classify picks backend, frontend, fullstack, infrastructure or documentation from files and criteria", "cf.py preflight checks Headroom, the semantic router and a fresh Codebase Memory index", "Each role's mandatory skill bundle is resolved; anything missing or drifted blocks the role, and nothing is substituted"] },
    { id: "context", side: true, t: "Context and memory", d: "Retrieval, not execution", c: "var(--violet)", kind: "Infrastructure, feeds every role",
      lead: "Informs what roles can see. Does none of their work.",
      pts: ["Codebase Memory MCP indexes the repository as a graph; preflight rejects an index older than the latest commit", "Headroom MCP compresses large tool output and returns the original by hash", "Acceptance criteria are never compressed", "Graph findings guide navigation. They are not evidence"],
      limit: "Whether a role actually used retrieved facts is visible only in transcripts." },
    { id: "planning", t: "Planning", d: "Decompose, find risks, draft the packet", c: "var(--planner)", kind: "Planner",
      lead: "Turns the task into one execution-ready Worker packet.",
      pts: ["Decomposes the work and lists risks", "Recommends a model tier", "Skipped only by the size gate: every criterion has a command and at most three files", "Skipping it skips nothing else: preflight, bundles, checks and the Verifier still run", "The ADHD variant explores divergent approaches when a fixed rule fires"],
      v1: "In 1.x the Planner also answers readiness and runs the final plan check." },
    { id: "routing", side: true, t: "Model selection", d: "Tiers, not authority", c: "var(--cyan)", kind: "Infrastructure, feeds dispatch",
      lead: "Chooses how strong a model each role gets. Changes nothing about what the role may do.",
      pts: ["The Planner's route tags go through Aurelio Labs' semantic-router with local bge-small embeddings", "A match maps to a Worker floor and a Verifier tier, for example Opus at high effort for a high-risk change", "Tags outside the trained vocabulary return no match instead of a guess"],
      v1: "An opt-in local route hint that the Manager can accept, ignore or override.",
      limit: "A stronger model still cannot approve its own work." },
    { id: "coord", t: "Execution coordination", d: "The Lead dispatches every role", c: "var(--manager)", kind: "Lead",
      lead: "The main session builds packets, dispatches each role and decides what happens next.",
      pts: ["Builds each packet and checks it against the pin", "Dispatches the Planner, every Worker and every Verifier", "Never implements when it delegates", "Never lets a Worker or Verifier choose its own capabilities"],
      v1: "In 1.x this is the Manager, the parent session, which validates every packet and writes no application code." },
    { id: "workers", t: "Specialized Workers", d: "One fresh Worker per attempt", c: "var(--worker)", kind: "Worker",
      lead: "Each attempt gets a fresh Worker chosen by task category.",
      pts: ["Agents such as flow-worker-frontend preload a fixed skill bundle from the registry", "Coding Workers carry methodology skills such as Ponytail, Karpathy Guidelines and Anti-Slop", "Reports changed files and test output; verdict, approved, self_review and skills_loaded are rejected"],
      v1: "In 1.x parallel Workers need authorized, isolated workspaces. One Worker mutates a workspace." },
    { id: "testing", t: "Testing", d: "Command check and mutation check", c: "var(--tester)", kind: "Lead, deterministic",
      lead: "Two machine checks run before anyone judges the work.",
      pts: ["The command check runs every criterion command and records Result A, marked independent: false", "The mutation check reverts the changed files in a temporary copy and reruns the commands, showing whether each can fail without the change", "A failing check goes straight to retry. A passing check still goes to the Verifier"],
      v1: "In 1.x a fresh Tester records executable, arguments, working directory, exit code and stdout SHA-256.",
      limit: "A mutation check proves a command can fail, not that it tests the criterion." },
    { id: "review", t: "Independent review", d: "A nonce-bound verdict", c: "var(--reviewer)", kind: "Verifier",
      lead: "The Verifier judges the change with its own evidence.",
      pts: ["Reruns commands and inspects the change", "Records whether each command would fail if its criterion were unmet", "Cannot pass a criterion whose command it judged meaningless", "Echoes a one-time nonce bound to the packet, report and check hashes", "Frontend Verifiers add rendered browser evidence"],
      v1: "In 1.x the Reviewer reruns the Tester's command itself and compares output hashes.",
      limit: "The Verifier has Bash. \"Never edits code\" is an instruction, not a sandbox." },
    { id: "iterate", t: "Feedback and iteration", d: "Fresh attempts, same criteria", c: "var(--fail)", kind: "Lead",
      lead: "A FAIL leads to another attempt, never to a softer check.",
      pts: ["A FAIL must carry corrections", "A fresh Worker gets the same pinned criteria plus prior_failure", "Three attempts, then the Lead escalates to you", "An invalid verdict is set aside and re-dispatched with a new nonce; a valid PASS or FAIL is never re-rolled"] },
    { id: "deliver", t: "Final delivery", d: "end verified, from evidence", c: "var(--owner)", kind: "Lead",
      lead: "cf.py end verified is derived from the run directory, never from a claim.",
      pts: ["The pin matches the log and attempts are contiguous", "Command and mutation checks ran, or were recorded as unavailable", "A PASS verdict echoes the dispatch nonce and its hashes still match", "Bundles were not blocked and model evidence shows no mismatch"],
      limit: "The gates catch mistakes and stale records, not a malicious Lead." },
  ];
  function architecture() {
    const spine = $("#arch-spine"), panel = $("#arch-panel");
    spine.innerHTML = ARCH.map((a) => `<li class="${a.side ? "side" : ""}" style="--c:${a.c}"><button type="button" aria-expanded="false" aria-controls="arch-panel" data-id="${a.id}"><span class="dot"></span><span><span class="t">${esc(a.t)}</span><span class="d">${esc(a.d)}</span></span></button></li>`).join("");
    const open = (id, fromClick) => {
      const a = ARCH.find((x) => x.id === id);
      spine.querySelectorAll("button").forEach((b) => b.setAttribute("aria-expanded", String(b.dataset.id === id)));
      panel.style.setProperty("--c", a.c);
      panel.innerHTML = `<p class="kind">${esc(a.kind)}</p><h3>${esc(a.t)}</h3><p class="lead">${esc(a.lead)}</p><ul>${a.pts.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>${a.v1 ? `<p class="v1"><b>1.x:</b> ${esc(a.v1.replace(/^In 1\.x /, "").replace(/^1\.x /, ""))}</p>` : ""}${a.limit ? `<p class="limit"><b>Limit:</b> ${esc(a.limit)}</p>` : ""}`;
      panel.classList.remove("swap"); void panel.offsetWidth; panel.classList.add("swap");
      if (fromClick && matchMedia("(max-width: 920px)").matches) panel.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "nearest" });
    };
    spine.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => open(b.dataset.id, true)));
    open("objective");

    const D = [
      ["Planning and execution", ["Planner", "var(--planner)", "Decides what should happen: tasks, risks and criteria. It is read-only."], ["Worker", "var(--worker)", "Makes it happen inside one bounded packet, without changing the criteria."]],
      ["Management and implementation", ["Lead or Manager", "var(--manager)", "Dispatches, validates and decides the next step. It never implements what it delegates."], ["Worker", "var(--worker)", "Implements, runs developer checks and reports. It never decides whether it is done."]],
      ["Testing and reviewing", ["Testing", "var(--tester)", "Runs the commands on the exact candidate and records what happened."], ["Review", "var(--reviewer)", "Judges whether those commands prove the criteria, and reruns them independently."]],
      ["Context and execution", ["Context retrieval", "var(--violet)", "Codebase Memory and Headroom change what a role can see and how much space it takes."], ["Execution", "var(--worker)", "Edits and commands. Retrieved facts never count as evidence."]],
      ["Model and responsibility", ["Model selection", "var(--cyan)", "The router chooses how strong a model each role gets."], ["Role contract", "var(--manager)", "Fixes what the role may do. A stronger model gets no extra authority."]],
    ];
    const tabs = $("#dist-tabs"), body = $("#dist-body");
    tabs.innerHTML = D.map((d, k) => `<button type="button" role="tab" id="dt-${k}" aria-controls="dist-body" aria-selected="${k === 0}" tabindex="${k === 0 ? 0 : -1}">${esc(d[0])}</button>`).join("");
    const btns = [...tabs.querySelectorAll("button")];
    const sel = (k, focus) => {
      btns.forEach((b, j) => { b.setAttribute("aria-selected", String(j === k)); b.tabIndex = j === k ? 0 : -1; });
      body.setAttribute("aria-labelledby", `dt-${k}`);
      const side = ([h, c, p]) => `<div class="side" style="--c:${c}"><h4>${esc(h)}</h4><p>${esc(p)}</p></div>`;
      body.innerHTML = side(D[k][1]) + `<div class="vs" aria-hidden="true">versus</div>` + side(D[k][2]);
      if (focus) btns[k].focus();
    };
    btns.forEach((b, k) => b.addEventListener("click", () => sel(k)));
    tabs.addEventListener("keydown", (e) => {
      const k = btns.indexOf(document.activeElement);
      if (e.key === "ArrowRight") sel((k + 1) % btns.length, true);
      if (e.key === "ArrowLeft") sel((k - 1 + btns.length) % btns.length, true);
    });
    sel(0);
  }

  /* ---------- starfield ---------- */
  function sky() {
    const cv = $("#sky"), ctx = cv.getContext("2d");
    let w, h, dpr, stars = [], raf = 0, last = 0;
    const tint = ["255,255,255", "205,220,255", "160,236,245", "190,180,255"];
    function size() {
      dpr = Math.min(devicePixelRatio || 1, 2);
      w = innerWidth; h = innerHeight;
      cv.width = w * dpr; cv.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.min(260, Math.round((w * h) / 6500));
      stars = Array.from({ length: n }, () => {
        const z = Math.random() ** 2 * 0.9 + 0.1;
        return { x: Math.random() * w, y: Math.random() * h * 1.4, z, r: z * 1.35 + 0.2, a: 0.25 + z * 0.6, ph: Math.random() * 6.28, c: tint[Math.random() < 0.82 ? (Math.random() < 0.6 ? 0 : 1) : Math.random() < 0.5 ? 2 : 3] };
      });
    }
    function draw(t) {
      const dt = Math.min(64, t - last || 16); last = t;
      ctx.clearRect(0, 0, w, h);
      const sy = scrollY;
      for (const s of stars) {
        s.x -= s.z * 0.012 * dt;
        if (s.x < -4) s.x = w + 4;
        let y = (s.y - sy * s.z * 0.12) % (h * 1.4);
        if (y < 0) y += h * 1.4;
        if (y > h + 4) continue;
        const tw = reduce ? 1 : 0.75 + 0.25 * Math.sin(t * 0.0012 * (0.4 + s.z) + s.ph);
        ctx.fillStyle = `rgba(${s.c},${(s.a * tw).toFixed(3)})`;
        ctx.beginPath(); ctx.arc(s.x, y, s.r, 0, 6.283); ctx.fill();
      }
      if (!reduce) raf = requestAnimationFrame(draw);
    }
    const start = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(draw); };
    size(); start();
    addEventListener("resize", () => { size(); if (reduce) draw(0); });
    if (reduce) addEventListener("scroll", () => requestAnimationFrame(draw), { passive: true });
    document.addEventListener("visibilitychange", () => { if (document.hidden) cancelAnimationFrame(raf); else if (!reduce) start(); });
  }

  /* ---------- nav highlight ---------- */
  function nav() {
    const links = [...document.querySelectorAll(".nav nav a")];
    const io = new IntersectionObserver((ens) => ens.forEach((en) => {
      if (!en.isIntersecting) return;
      links.forEach((a) => a.classList.toggle("is-here", a.getAttribute("href") === "#" + en.target.id));
    }), { rootMargin: "-45% 0px -50% 0px" });
    document.querySelectorAll("main section[id]").forEach((s) => io.observe(s));
  }

  sky(); hero(); workflow(); simulation(); architecture(); nav();
})();
