/* CouncilFlow showcase. Vanilla JS + GSAP/ScrollTrigger + Lenis (vendored, no network).
   Every animation here is conceptual: nothing reads or simulates a real run. */
(function () {
  "use strict";
  var root = document.documentElement;
  var hasGsap = typeof window.gsap !== "undefined" && typeof window.ScrollTrigger !== "undefined";
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  var NS = "http://www.w3.org/2000/svg";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };

  /* ---------------- content (all from the repository's own docs) ---------------- */
  var ROLES = {
    owner:    { name: "Owner",    c: "var(--owner)",    tag: "sets the goal",
      does: ["Sets goals and constraints", "Approves consequential scope or authorization changes", "Decides required subjective acceptance"],
      never: ["Write application code as part of the workflow"],
      packets: "approval.decision" },
    planner:  { name: "Planner",  c: "var(--planner)",  tag: "freezes the criteria",
      does: ["Publishes the original objective, scope and acceptance", "Writes exact, task-specific Worker instructions", "Checks the finished outcome against the original plan"],
      never: ["Write application code", "Explore application source on its own", "Lower the criteria"],
      packets: "plan.publish, plan.check" },
    manager:  { name: "Manager",  c: "var(--manager)",  tag: "the only voice back",
      does: ["Coordinates, and is the only role that talks to the Owner", "Checks a plan is READY before any Worker dispatch", "Delegates, weighs evidence, records accept / reject / rework / escalate"],
      never: ["Write application code", "Take a Worker's word as verification", "Rewrite Planner instructions or weaken acceptance"],
      packets: "job.assign, task.decision, plan.progress, approval.request" },
    worker:   { name: "Worker",   c: "var(--worker)",   tag: "builds one attempt",
      does: ["Makes a fresh, bounded attempt", "Follows the Planner's instructions exactly and in order", "Runs developer checks; reports changed files and candidate"],
      never: ["Plan, reorder or add steps", "Judge or approve its own work", "Expand scope"],
      packets: "job.report" },
    tester:   { name: "Tester",   c: "var(--tester)",   tag: "checks the exact candidate",
      does: ["Independently runs the original acceptance on that exact candidate", "Records command, arguments, working directory, exit code and stdout SHA-256"],
      never: ["Repair the product", "Approve its own pass/fail reference"],
      packets: "job.report" },
    reviewer: { name: "Reviewer", c: "var(--reviewer)", tag: "reruns it alone",
      does: ["Compares the frozen plan, the candidate and the Tester's evidence", "Reruns one Tester-declared deterministic command, independently", "Reports matches and mismatches to the Manager"],
      never: ["Implement", "Change criteria", "Replace the Tester"],
      packets: "job.report" }
  };
  var ORDER = ["owner", "planner", "manager", "worker", "tester", "reviewer"];

  var STEPS = [
    { role: "owner",    title: "States the goal.", body: "The Owner gives an ordinary coding goal with scope and constraints. Everything that follows is measured against it.", packet: "A goal in plain language", never: "Writing application code" },
    { role: "planner",  title: "Freezes what “done” means.", body: "The Planner publishes the objective, scope and acceptance criteria, plus exact instructions for the Worker. Supplied criteria are bound to their original bytes and hash first.", packet: "plan.publish", never: "Writing application code" },
    { role: "manager",  title: "Checks the plan, then delegates.", body: "Before any dispatch the Manager confirms the plan is READY and the instructions match the selected task exactly. It sits between every handoff that follows.", packet: "job.assign", never: "Rewriting the Planner's instructions" },
    { role: "worker",   title: "Builds one bounded attempt.", body: "A fresh Worker follows the instructions in order, runs its own developer checks and reports what changed. It cannot approve itself.", packet: "job.report with changed files and a candidate", never: "Judging its own work" },
    { role: "tester",   title: "Tests the exact candidate.", body: "A separate Tester runs the original acceptance against the candidate, recording each deterministic command with its exit code and output hash.", packet: "job.report with checks and command records", never: "Repairing the product" },
    { role: "reviewer", title: "Compares, then reruns.", body: "A separate Reviewer compares frozen plan, candidate and Tester evidence, then reruns the declared command itself. Both results are kept; a mismatch fails review.", packet: "job.report with a comparison", never: "Implementing or changing criteria" },
    { role: "manager",  title: "Decides from evidence.", body: "The Manager records accept, reject, rework or escalate. A failed mandatory check cannot be accepted; rework goes to a fresh Worker under unchanged criteria.", packet: "task.decision, then plan.progress", never: "Writing application code" },
    { role: "planner",  title: "Checks the original objective.", body: "The Planner repeats its source-fidelity check and answers against the original acceptance, not a rewritten Worker checklist.", packet: "plan.check", never: "Lowering the criteria" },
    { role: "owner",    title: "Hears one summary.", body: "The Owner hears one summary from the Manager, in concise natural language, with what was checked and what was not.", packet: "A short result in plain language", never: "Receiving internal envelopes or long logs by default" }
  ];

  /* packet route: node per waypoint, hop = one move between two waypoints */
  var NODE_POS = { owner: [300, 62], planner: [92, 196], manager: [312, 292], worker: [112, 452], tester: [318, 498], reviewer: [516, 424] };
  var ROUTE = ["owner", "planner", "manager", "worker", "manager", "tester", "manager", "reviewer", "manager", "planner", "owner"];
  var STEP_U = [0, 1, 2, 3, 5, 7, 8, 9, 10];
  var REVERSE = [false, false, false, true, false, true, false, true, true, true]; // hop i: ROUTE[i] -> ROUTE[i+1]

  var ICONS = {
    owner: "M-11 0 Q0 -10 11 0 Q0 10 -11 0 M0 0 h.01",
    planner: "M-9 -6h18 M-9 0h11 M-9 6h15",
    manager: "M0 -10v20 M-10 0h20 M-6 -6l12 12",
    worker: "M-4 -8l-7 8 7 8 M4 -8l7 8-7 8",
    tester: "M-9 1l5 6 12 -13",
    reviewer: "M-2 -3 m-7 0 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 M3 2l8 8"
  };

  /* ---------------- graph ---------------- */
  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  function buildGraph(svg, opts) {
    opts = opts || {};
    var gEdges = el("g", {}, svg), gTrail = el("g", {}, svg), gNodes = el("g", {}, svg), gTop = el("g", {}, svg);
    var hops = [], trails = [], nodes = {};

    for (var i = 0; i < ROUTE.length - 1; i++) {
      var a = NODE_POS[ROUTE[i]], b = NODE_POS[ROUTE[i + 1]];
      var d;
      if (REVERSE[i]) {
        var mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy);
        var nx = -dy / len, ny = dx / len, bow = 30;
        d = "M" + a[0] + " " + a[1] + " Q" + (mx + nx * bow) + " " + (my + ny * bow) + " " + b[0] + " " + b[1];
      } else {
        d = "M" + a[0] + " " + a[1] + " L" + b[0] + " " + b[1];
      }
      var base = el("path", { d: d, "class": "edge" + (REVERSE[i] ? " ret" : "") }, gEdges);
      var tr = el("path", { d: d, "class": "trail" }, gTrail);
      var L = base.getTotalLength();
      tr.style.setProperty("--c", ROLES[ROUTE[i + 1]].c);
      tr.style.strokeDasharray = "0 " + L;
      hops.push({ path: base, len: L });
      trails.push(tr);
    }

    ORDER.forEach(function (k) {
      var p = NODE_POS[k], g = el("g", { "class": "node", transform: "translate(" + p[0] + " " + p[1] + ")" }, gNodes);
      g.style.setProperty("--c", ROLES[k].c);
      el("circle", { "class": "halo", r: 50 }, g);
      el("circle", { "class": "core", r: 34 }, g);
      el("path", { "class": "ico", d: ICONS[k] }, g);
      var t = el("text", { y: 58 }, g); t.textContent = ROLES[k].name;
      nodes[k] = g;
    });

    var flag = el("text", { "class": "flag", x: NODE_POS.tester[0], y: NODE_POS.tester[1] - 52, opacity: 0 }, gTop);
    var packet = el("circle", { "class": "packet", r: 7, cx: NODE_POS.owner[0], cy: NODE_POS.owner[1] }, gTop);
    var ring = el("circle", { r: 13, fill: "none", stroke: "var(--bone)", "stroke-width": 1, opacity: 0.35, cx: NODE_POS.owner[0], cy: NODE_POS.owner[1] }, gTop);

    var activeKey = null;
    function light(key) {
      if (key === activeKey) return;
      activeKey = key;
      ORDER.forEach(function (k) {
        var on = k === key;
        nodes[k].classList.toggle("on", on);
        if (hasGsap) gsap.to($(".halo", nodes[k]), { opacity: on ? 0.18 : 0, scale: on ? 1 : 0.7, duration: 0.5, ease: "power3.out", overwrite: true, transformOrigin: "50% 50%" });
        else $(".halo", nodes[k]).style.opacity = on ? 0.18 : 0;
      });
    }

    var api = {
      nodes: nodes,
      u: 0,
      setU: function (u) {
        u = clamp(u, 0, ROUTE.length - 1);
        api.u = u;
        var h = Math.min(hops.length - 1, Math.floor(u)), f = u - h;
        var pt = hops[h].path.getPointAtLength(f * hops[h].len);
        packet.setAttribute("cx", pt.x); packet.setAttribute("cy", pt.y);
        ring.setAttribute("cx", pt.x); ring.setAttribute("cy", pt.y);
        for (var i = 0; i < hops.length; i++) {
          var vis = clamp(u - i, 0, 1) * hops[i].len;
          trails[i].style.strokeDasharray = vis + " " + (hops[i].len + 2);
        }
        var near = ROUTE[Math.round(u)];
        light(near);
        return near;
      },
      flag: function (text) {
        flag.textContent = text || "";
        flag.setAttribute("opacity", text ? 1 : 0);
        nodes.tester.classList.toggle("fail", !!text);
      },
      clearTrails: function () { trails.forEach(function (t, i) { t.style.strokeDasharray = "0 " + (hops[i].len + 2); }); }
    };
    api.setU(0);
    return api;
  }

  /* ---------------- hero ---------------- */
  var heroGraph = buildGraph($("#graph-hero"));
  var heroTl = null;
  function startHeroLoop() {
    var cap = $("#hero-cap"), replay = $("#hero-replay");
    var finalText = "A failed check sends the work back to a fresh Worker. The criteria never change.";
    if (!hasGsap || reduced) { heroGraph.setU(10); cap.textContent = finalText; replay.hidden = true; return; }
    var st = { u: 2 };
    function play() {
      replay.hidden = false;
      if (heroTl) heroTl.kill();
      heroGraph.clearTrails(); heroGraph.flag(""); st.u = 2; heroGraph.setU(2); cap.textContent = ""; cap.classList.remove("bad");
      var prev = 2;
      heroTl = gsap.timeline({ delay: 0.8 });
      RW.forEach(function (ev) {
        var from = ev.jump ? 2 : prev;
        heroTl.add(function () {
          if (ev.jump) { heroGraph.clearTrails(); st.u = 2; heroGraph.setU(2); }
          heroGraph.flag(ev.flag || ""); cap.textContent = ev.text; cap.classList.toggle("bad", !!ev.bad);
        });
        heroTl.to(st, { u: ev.u, duration: 0.45 + 0.22 * Math.abs(ev.u - from), ease: "power2.inOut", onUpdate: function () { heroGraph.setU(st.u); } });
        heroTl.to({}, { duration: ev.bad ? 1.9 : 1.1 });
        prev = ev.u;
      });
      heroTl.add(function () { heroGraph.flag(""); cap.textContent = finalText; cap.classList.remove("bad"); });
    }
    play();
    replay.addEventListener("click", play);
    ScrollTrigger.create({ trigger: ".hero", start: "top top", end: "bottom top", onToggle: function (s) { s.isActive ? heroTl.play() : heroTl.pause(); } });
    if (scrollY > innerHeight * 0.9) heroTl.pause();
  }

  /* ---------------- loop story ---------------- */
  var loopGraph = buildGraph($("#graph-loop"));
  var loopCard = $(".loop-card"), stepIdx = -1;
  var dotsWrap = $("#step-dots");
  var dots = STEPS.map(function (s, i) {
    var li = document.createElement("li"), b = document.createElement("button");
    b.type = "button"; b.setAttribute("aria-label", "Step " + (i + 1) + ": " + ROLES[s.role].name);
    b.style.setProperty("--c", ROLES[s.role].c);
    b.addEventListener("click", function () { goStep(i); });
    li.appendChild(b); dotsWrap.appendChild(li); return b;
  });
  var loopST = null, targetIdx = 0;

  var lastPaint = 0;
  function paintStep(i) {
    if (i === stepIdx) return;
    var first = stepIdx === -1;
    stepIdx = i; targetIdx = i;
    var s = STEPS[i], r = ROLES[s.role];
    loopCard.style.setProperty("--c", r.c);
    var apply = function () {
      $("#step-n").textContent = i + 1;
      var rt = $("#step-role"); rt.textContent = r.name; rt.style.setProperty("--c", r.c);
      $("#step-title").textContent = s.title;
      $("#step-body").textContent = s.body;
      $("#step-packet").innerHTML = ""; var c = document.createElement("code"); c.textContent = s.packet; $("#step-packet").appendChild(c);
      $("#step-never").textContent = s.never;
      dots.forEach(function (d, k) { d.classList.toggle("done", k < i); if (k === i) d.setAttribute("aria-current", "step"); else d.removeAttribute("aria-current"); });
    };
    if (hasGsap && !reduced && !first) {
      var kids = [$("#step-title"), $("#step-body"), $(".step-facts")], now = performance.now();
      gsap.killTweensOf(kids);
      if (now - lastPaint < 180) gsap.set(kids, { opacity: 1, y: 0 });
      else gsap.fromTo(kids, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.45, ease: "expo.out", stagger: 0.04, overwrite: "auto" });
      lastPaint = now;
    }
    apply();
  }

  function stepFromT(t) { return clamp(Math.round(t), 0, STEPS.length - 1); }
  function uFromT(t) {
    t = clamp(t, 0, STEPS.length - 1);
    var i = Math.min(STEPS.length - 2, Math.floor(t)), f = t - i;
    return STEP_U[i] + (STEP_U[i + 1] - STEP_U[i]) * f;
  }

  function announce(i) { $("#step-live").textContent = "Step " + (i + 1) + " of 9: " + ROLES[STEPS[i].role].name + ". " + STEPS[i].title; }
  function goStep(i) {
    i = clamp(i, 0, STEPS.length - 1);
    targetIdx = i; announce(i);
    if (loopST && !reduced && window.__scrollTo) {
      var y = loopST.start + (i / (STEPS.length - 1)) * 0.94 * (loopST.end - loopST.start);
      window.__scrollTo(y);
    } else {
      loopGraph.setU(STEP_U[i]); paintStep(i);
    }
  }
  $(".loop-card .prev").addEventListener("click", function () { goStep(targetIdx - 1); });
  $(".loop-card .next").addEventListener("click", function () { goStep(targetIdx + 1); });
  paintStep(0);

  /* ---------------- roles accordion ---------------- */
  var idxList = $("#role-index");
  ORDER.forEach(function (k, n) {
    var r = ROLES[k], li = document.createElement("li");
    li.style.setProperty("--c", r.c);
    var open = n === 0;
    li.innerHTML =
      '<button type="button" class="role-btn" aria-expanded="' + open + '" aria-controls="rp-' + k + '" id="rb-' + k + '">' +
      '<span class="role-dot" aria-hidden="true"></span><span class="role-name">' + r.name + '</span><span class="role-tagline">' + r.tag + '</span></button>' +
      '<div class="role-panel" id="rp-' + k + '" data-open="' + open + '"><div><div class="role-inner">' +
      '<div><h4>Does</h4><ul>' + r.does.map(function (t) { return "<li>" + t + "</li>"; }).join("") + '</ul></div>' +
      '<div><h4>Never</h4><ul class="nope">' + r.never.map(function (t) { return "<li>" + t + "</li>"; }).join("") + '</ul></div>' +
      '<p class="packets">Controlled packets: <b>' + r.packets + '</b></p></div></div></div>';
    idxList.appendChild(li);
  });
  idxList.addEventListener("click", function (e) {
    var btn = e.target.closest(".role-btn"); if (!btn) return;
    var was = btn.getAttribute("aria-expanded") === "true";
    $$(".role-btn", idxList).forEach(function (b) { b.setAttribute("aria-expanded", "false"); b.nextElementSibling.dataset.open = "false"; });
    if (!was) { btn.setAttribute("aria-expanded", "true"); btn.nextElementSibling.dataset.open = "true"; }
    if (hasGsap) setTimeout(function () { ScrollTrigger.refresh(); }, 650);
  });

  /* ---------------- rework demo ---------------- */
  var rwGraph = buildGraph($("#graph-rework"));
  var RW = [
    { u: 3, role: "worker",   text: "Attempt 1: a fresh Worker builds a candidate and reports its changed files." },
    { u: 5, role: "tester",   text: "The Tester runs the original acceptance on that exact candidate. AC-2 fails.", flag: "AC-2 failed", bad: true },
    { u: 6, role: "manager",  text: "The Manager records task.decision: rework. The failed criterion and its evidence are preserved. The criteria are not edited." },
    { u: 3, role: "worker",   text: "Attempt 2: a fresh Worker works under the same frozen criteria.", jump: true },
    { u: 5, role: "tester",   text: "The Tester reruns the checks on the new candidate. AC-2 passes." },
    { u: 7, role: "reviewer", text: "The Reviewer compares plan, candidate and Tester evidence, then reruns the declared command itself. The two results match." },
    { u: 9, role: "planner",  text: "The Planner checks the outcome against the original acceptance." },
    { u: 10, role: "owner",   text: "The Owner hears one summary from the Manager." }
  ];
  var rwQueue = 0, rwBusy = false, rwI = -1, rwU = { u: 2 }, rwLog = $("#rw-log"), rwNext = $("#rw-next");
  function rwEmpty() { rwLog.innerHTML = '<li class="empty">Press “Next event” to start. Nothing has happened yet.</li>'; }
  rwGraph.setU(2); rwEmpty();
  function rwAdvance() {
    if (rwBusy) { rwQueue = 1; return; }
    if (rwI >= RW.length - 1) return;
    rwI++;
    var ev = RW[rwI], r = ROLES[ev.role];
    if (rwI === 0) rwLog.innerHTML = "";
    var li = document.createElement("li"); li.style.setProperty("--c", r.c); if (ev.bad) li.className = "bad";
    li.innerHTML = "<b></b><span></span>"; $("b", li).textContent = r.name; $("span", li).textContent = ev.text;
    rwLog.appendChild(li);
    rwGraph.flag(ev.flag || "");
    if (ev.jump) { if (hasGsap) gsap.killTweensOf(rwU); rwGraph.clearTrails(); rwU.u = 2; rwGraph.setU(2); }
    var go = function () { rwGraph.setU(rwU.u); };
    if (hasGsap && !reduced) {
      rwBusy = true;
      gsap.fromTo(li, { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.5, ease: "expo.out" });
      gsap.to(rwU, { u: ev.u, duration: 0.5 + 0.28 * Math.abs(ev.u - rwU.u), ease: "power2.inOut", onUpdate: go, onComplete: function () { rwBusy = false; if (rwQueue) { rwQueue = 0; rwAdvance(); } } });
    } else { rwU.u = ev.u; go(); }
    if (rwI >= RW.length - 1) { rwNext.setAttribute("aria-disabled", "true"); rwNext.querySelector("span").textContent = "Finished"; }
  }
  rwNext.addEventListener("click", rwAdvance);
  $("#rw-reset").addEventListener("click", function () {
    if (hasGsap) gsap.killTweensOf(rwU);
    rwI = -1; rwU.u = 2; rwGraph.clearTrails(); rwGraph.flag(""); rwGraph.setU(2); rwEmpty();
    rwBusy = false; rwQueue = 0; rwNext.removeAttribute("aria-disabled"); rwNext.querySelector("span").textContent = "Next event";
  });

  /* ---------------- ledger ---------------- */
  /* r = receipts: repo paths that back the row (links resolve from site/). A row without receipts is not allowed to be "ok". */
  var SK = ".agents/skills/council-flow/";
  var LEDGER = [
    { n: "Codex-native skill with role agents", w: "<code>.agents/skills/council-flow/</code> and <code>.codex/agents/*.toml</code>", s: "Supported · run 01 partial", k: "partial", c: "var(--worker)",
      r: [[SK + "SKILL.md", "the skill itself"], [".codex/agents/council-worker.toml", "one of four native role definitions"]] },
    { n: "Strict JSON packet contract", w: "<code>scripts/contracts.py</code>, <code>references/message-contract.json</code>", s: "Offline-tested", k: "ok", c: "var(--tester)",
      r: [[SK + "scripts/contracts.py", "validator"], [SK + "references/message-contract.json", "the contract"], ["tests/test_contracts.py", "its tests"]] },
    { n: "Frozen criteria bound to original bytes", w: "<code>references/source-fidelity.md</code>", s: "Offline-tested", k: "ok", c: "var(--tester)",
      r: [[SK + "references/source-fidelity.md", "the rule"], ["tests/test_original_source.py", "its tests"]] },
    { n: "Independent deterministic rerun by the Reviewer", w: "Required by the skill; recorded in Tester and Reviewer reports", s: "Specified in skill", k: "partial", c: "var(--worker)",
      r: [[SK + "SKILL.md", "where it is required"], ["tests/test_tester_reviewer_upgrade.py", "static checks only; no real role independence"]] },
    { n: "Read-only run board", w: "<code>.agents/skills/council-flow/dashboard/</code>. Reads files you choose; does not authenticate them", s: "Local tool", k: "ok", c: "var(--tester)",
      r: [[SK + "dashboard/index.html", "the board"]] },
    { n: "Codebase Memory context", w: "Optional; uses the existing MCP when available", s: "Static checks only", k: "partial", c: "var(--worker)",
      r: [["tests/test_codebase_memory_integration.py", "static checks"]] },
    { n: "Opt-in routing hint", w: "<code>scripts/route.py</code>. Off unless configured; the Manager may override", s: "Opt-in", k: "ok", c: "var(--tester)",
      r: [[SK + "scripts/route.py", "the script"]] },
    { n: "Agent Efficiency helpers", w: "<code>scripts/efficiency/</code>", s: "Live billing unverified", k: "partial", c: "var(--worker)",
      r: [[SK + "scripts/efficiency/", "helpers"], ["tests/test_efficiency_pipeline.py", "offline pipeline test"]] },
    { n: "Claude Code plugin", w: "<code>plugins/councilflow/</code>. Historical prototype, one recorded smoke run", s: "Possible extension", k: "open", c: "var(--faint)",
      r: [["plugins/councilflow/", "prototype only"], ["tests/test_claude_plugin.py", "static checks"]] }
  ];
  var ledger = $("#ledger");
  LEDGER.forEach(function (x, i) {
    var li = document.createElement("li"); li.style.setProperty("--c", x.c); li.className = "k-" + x.k;
    var id = "lr-" + i;
    li.innerHTML = '<span class="l-name">' + x.n + '</span><span class="l-where">' + x.w + '</span>' +
      '<div class="l-stat ' + (x.k === "open" ? "open" : "") + '"><span>' + x.s + '</span><button type="button" class="l-rcpt" aria-expanded="false" aria-controls="' + id + '">Receipts (' + x.r.length + ')</button></div>' +
      '<div class="l-drawer" id="' + id + '"><div><ul>' + x.r.map(function (r) { return '<li><a href="../' + r[0] + '"><code>' + r[0] + '</code></a><span>' + r[1] + '</span></li>'; }).join("") + '</ul></div></div>';
    ledger.appendChild(li);
  });
  ledger.addEventListener("click", function (e) {
    var b = e.target.closest(".l-rcpt"); if (!b) return;
    var open = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", open); b.closest("li").classList.toggle("open", open);
    if (hasGsap) setTimeout(function () { ScrollTrigger.refresh(); }, 650);
  });

  /* ---------------- copy ---------------- */
  var copyBtn = $("#copy");
  copyBtn.addEventListener("click", function () {
    var text = $("#cmd-text").textContent, label = $("span", copyBtn);
    var done = function (ok) { label.textContent = ok ? "Copied" : "Press Ctrl+C"; setTimeout(function () { label.textContent = "Copy"; }, 1800); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { sel(); done(false); });
    else { sel(); done(false); }
    function sel() { var r = document.createRange(); r.selectNodeContents($("#cmd-text")); var s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  });

  /* ---------------- everything below needs GSAP ---------------- */
  if (!hasGsap) { startHeroLoop(); return; }
  gsap.registerPlugin(ScrollTrigger);
  root.classList.add("js");

  /* smooth scroll (single Lenis instance, driven by GSAP's ticker) */
  var lenis = null;
  if (!reduced && typeof window.Lenis !== "undefined") {
    lenis = new Lenis({ lerp: 0.1, wheelMultiplier: 0.95 });
    lenis.on("scroll", ScrollTrigger.update);
    gsap.ticker.add(function (t) { lenis.raf(t * 1000); });
    gsap.ticker.lagSmoothing(0);
  }
  window.__scrollTo = function (y) { if (lenis) lenis.scrollTo(y, { duration: 1.1 }); else window.scrollTo({ top: y, behavior: reduced ? "auto" : "smooth" }); };
  $$('a[href^="#"]').forEach(function (a) {
    a.addEventListener("click", function (e) {
      var id = a.getAttribute("href"); if (id.length < 2) return;
      var t = $(id); if (!t) return; e.preventDefault();
      var y = id === "#loop" ? t.getBoundingClientRect().top + scrollY : t.getBoundingClientRect().top + scrollY - 0;
      window.__scrollTo(y); history.replaceState(null, "", id);
      t.setAttribute("tabindex", "-1"); t.focus({ preventScroll: true });
    });
  });

  /* hero entrance */
  var intro = gsap.timeline({ defaults: { ease: "expo.out" } });
  if (!reduced) {
    /* the one orchestrated moment: headline lifts in, a gold rule draws, then the graph draws itself edge by edge */
    var edges = $$(".hero-graph .edge:not(.ret)");
    edges.forEach(function (p) { var L = p.getTotalLength(); p.style.strokeDasharray = L; p.style.strokeDashoffset = L; });
    intro.from(".display .ln > span", { yPercent: 112, rotate: 3, transformOrigin: "0% 100%", duration: 1.5, stagger: 0.14 })
      .from(".hero-rule", { scaleX: 0, duration: 1.3, ease: "power3.inOut" }, "-=1.0")
      .from(".hero-lede, .hero-actions, .fine", { opacity: 0, y: 24, duration: 1, stagger: 0.1 }, "-=0.9")
      .from(".hero-graph .node", { opacity: 0, scale: 0.6, transformOrigin: "50% 50%", duration: 1, stagger: 0.08 }, "-=1.1")
      .to(edges, { strokeDashoffset: 0, duration: 1.6, stagger: 0.08, ease: "power2.inOut", onComplete: function () { edges.forEach(function (p) { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; }); } }, "<")
      .from(".hero-graph .edge.ret", { opacity: 0, duration: 1.2 }, "<")
      .from(".bar", { opacity: 0, y: -16, duration: 0.9 }, "-=1.2");
  }
  startHeroLoop();

  /* current-section indicator in the header */
  var navLinks = $$(".bar nav a:not(.bar-cta)");
  function setActiveNav(id) {
    navLinks.forEach(function (a) { if (a.getAttribute("href") === "#" + id) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current"); });
  }
  if ("IntersectionObserver" in window) {
    var secIO = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) setActiveNav(e.target.id); });
    }, { rootMargin: "-45% 0px -54% 0px" });
    ["loop", "roles", "rework", "evidence", "status", "install"].forEach(function (id) { secIO.observe($("#" + id)); });
    var heroIO = new IntersectionObserver(function (en) { if (en[0].isIntersecting) setActiveNav(""); }, { rootMargin: "-45% 0px -54% 0px" });
    heroIO.observe($(".hero"));
  }

  /* variable-axis headline that leans toward the pointer */
  var axis = { s: 100, w: 300 };
  var vary = $$(".display em.vary");
  function paintAxis() { vary.forEach(function (e) { e.style.setProperty("--wd", axis.s); e.style.setProperty("--wg", axis.w); }); }
  paintAxis();
  if (finePointer && !reduced) {
    $(".hero").addEventListener("pointermove", function (e) {
      var nx = e.clientX / innerWidth, ny = e.clientY / innerHeight;
      gsap.to(axis, { s: 100 - nx * 25, w: 300 + ny * 450, duration: 0.9, ease: "power3.out", overwrite: true, onUpdate: paintAxis });
    });
  }

  /* gold light that follows the pointer across the hero */
  if (finePointer && !reduced) {
    var spotEl = $(".spot"), sp = { x: 72, y: 34 };
    $(".hero").addEventListener("pointermove", function (e) {
      var r = this.getBoundingClientRect();
      gsap.to(sp, { x: (e.clientX - r.left) / r.width * 100, y: (e.clientY - r.top) / r.height * 100, duration: 1.2, ease: "power3.out", overwrite: true, onUpdate: function () { spotEl.style.setProperty("--sx", sp.x); spotEl.style.setProperty("--sy", sp.y); } });
    });
  }

  /* page thread + hero parallax + closing type drift */
  gsap.to(".thread i", { scaleY: 1, ease: "none", scrollTrigger: { start: 0, end: "max", scrub: 0.3 } });
  if (!reduced) {
    gsap.to(".hero-graph", { yPercent: -10, ease: "none", scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });
    gsap.fromTo(".close-type", { xPercent: 6 }, { xPercent: -5, ease: "none", scrollTrigger: { trigger: ".close", start: "top bottom", end: "top 20%", scrub: true } });
    /* outlined wordmark fills with gold as it scrolls into place */
    gsap.fromTo(".close-type", { "--fill": "0%" }, { "--fill": "100%", ease: "none", scrollTrigger: { trigger: ".close", start: "top 75%", end: "top 15%", scrub: true } });
  }

  /* pinned loop: scroll scrubs the packet, text follows the nearest step */
  var mm = gsap.matchMedia();
  mm.add("(prefers-reduced-motion: no-preference) and (min-height: 480px)", function () {
    loopST = ScrollTrigger.create({
      trigger: ".loop", start: "top top", end: function () { return "+=" + Math.round(innerHeight * 0.4 * (STEPS.length - 1)); },
      pin: ".loop-pin", scrub: 0.5, anticipatePin: 1,
      onUpdate: function (self) {
        var t = Math.min(1, self.progress / 0.94) * (STEPS.length - 1);
        loopGraph.setU(uFromT(t)); paintStep(stepFromT(t));
      }
    });
    return function () { loopST && loopST.kill(); loopST = null; };
  });

  /* scroll reveals: different gestures for different content */
  if (!reduced) {
    $$(".h2").forEach(function (h) {
      if (h.closest(".loop-head")) return;
      gsap.from(h, { clipPath: "inset(0 0 100% 0)", y: 36, filter: "blur(10px)", duration: 1.3, ease: "expo.out", clearProps: "filter,clipPath", scrollTrigger: { trigger: h, start: "top 85%", once: true } });
    });
    [".roles-intro p", ".rework-copy > p, .rework-controls", ".status-lede", ".install-steps", ".cmd", ".close-links a"].forEach(function (sel) {
      $$(sel).forEach(function (n, i) { gsap.from(n, { opacity: 0, y: 26, duration: 1, ease: "expo.out", delay: i * 0.05, scrollTrigger: { trigger: n, start: "top 90%", once: true } }); });
    });
    ScrollTrigger.batch(".role-index li", { start: "top 92%", once: true, onEnter: function (b) { gsap.from(b, { opacity: 0, x: 48, duration: 1, ease: "expo.out", stagger: 0.09 }); } });
    ScrollTrigger.batch(".plain li", { start: "top 90%", once: true, onEnter: function (b) { gsap.from(b, { opacity: 0, y: 30, duration: 1, ease: "expo.out", stagger: 0.12 }); } });
    ScrollTrigger.batch(".ledger > li", { start: "top 94%", once: true, onEnter: function (b) { gsap.from(b, { opacity: 0, x: -30, duration: 0.9, ease: "expo.out", stagger: 0.06 }); } });
    var tilt = innerWidth > 960;
    gsap.fromTo(".specimen", { opacity: 0, rotate: tilt ? 5 : 0, y: 60 }, { opacity: 1, rotate: tilt ? 1.2 : 0, y: 0, duration: 1.4, ease: "expo.out", scrollTrigger: { trigger: ".specimen", start: "top 88%", once: true } });
    gsap.from(".rework-stage", { opacity: 0, y: 50, duration: 1.2, ease: "expo.out", scrollTrigger: { trigger: ".rework-stage", start: "top 88%", once: true } });
  }

  /* pointer niceties: magnetic controls + cursor ring */
  if (finePointer && !reduced) {
    $$("[data-magnet]").forEach(function (m) {
      var xt = gsap.quickTo(m, "x", { duration: 0.6, ease: "elastic.out(1, 0.55)" }), yt = gsap.quickTo(m, "y", { duration: 0.6, ease: "elastic.out(1, 0.55)" });
      m.addEventListener("pointermove", function (e) { var r = m.getBoundingClientRect(); xt((e.clientX - r.left - r.width / 2) * 0.28); yt((e.clientY - r.top - r.height / 2) * 0.35); });
      m.addEventListener("pointerleave", function () { xt(0); yt(0); });
    });
    /* specimen card tilts toward the pointer; the CSS sheen follows via --px/--py */
    var spec = $(".specimen");
    gsap.set(spec, { transformPerspective: 900 });
    var rx = gsap.quickTo(spec, "rotationX", { duration: 0.7, ease: "power3.out" }), ry = gsap.quickTo(spec, "rotationY", { duration: 0.7, ease: "power3.out" });
    spec.addEventListener("pointermove", function (e) {
      var r = spec.getBoundingClientRect(), px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
      rx(-(py - 0.5) * 8); ry((px - 0.5) * 10);
      spec.style.setProperty("--px", px * 100 + "%"); spec.style.setProperty("--py", py * 100 + "%");
    });
    spec.addEventListener("pointerleave", function () { rx(0); ry(0); });
    var cur = $(".cursor"), cx = gsap.quickTo(cur, "x", { duration: 0.35, ease: "power3.out" }), cy = gsap.quickTo(cur, "y", { duration: 0.35, ease: "power3.out" });
    window.addEventListener("pointermove", function (e) { cx(e.clientX); cy(e.clientY); }, { passive: true });
    document.addEventListener("pointerover", function (e) { cur.classList.toggle("on-link", !!e.target.closest("a, button, [data-magnet]")); });
  }

  window.addEventListener("load", function () {
    ScrollTrigger.refresh();
    if (location.hash.length > 1) { var t = document.getElementById(decodeURIComponent(location.hash.slice(1))); if (t) window.scrollTo(0, t.getBoundingClientRect().top + scrollY); }
  });
})();
