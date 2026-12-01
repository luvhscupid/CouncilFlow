// CouncilFlow explainer. Illustrative only: nothing here reads or records a real run.
(function () {
  "use strict";
  document.documentElement.classList.remove("no-js");

  /* ---------- Shared registry: agents and stages ---------- */

  const box = (tl, hz, tr, v, bl, br) => (g) => tl + hz + hz + hz + tr + "\n" + v + " " + g + " " + v + "\n" + bl + hz + hz + hz + br;
  const dbl = box("╔", "═", "╗", "║", "╚", "╝"), rnd = box("╭", "─", "╮", "│", "╰", "╯"), sq = box("┌", "─", "┐", "│", "└", "┘");
  const hvy = box("┏", "━", "┓", "┃", "┗", "┛"), dsh = box("┌", "╌", "┐", "╎", "└", "┘"), rev = box("╓", "─", "╖", "║", "╙", "╜");
  const ruled = box("╒", "═", "╕", "│", "╘", "╛");

  const AGENTS = [
    { id: "owner", name: "Owner", flow: "1.x", glyph: "◆", color: "--c-owner", frames: [dbl("◆"), dbl("◈")],
      sub: "human authority",
      purpose: "The human authority. Defines the objective, establishes what success means, and keeps control of the task.",
      responsibilities: ["State the goal, scope and constraints", "Define observable acceptance, or supply frozen criteria", "Make consequential new-scope and subjective decisions", "Receive concise results from the Manager"],
      inputs: ["Concise natural-language progress and results from the Manager", "An approval request, only for a concrete necessary decision"],
      outputs: ["The coding goal and constraints", "Optional frozen criteria or an Owner-approved plan", "Approval decisions, recorded only from real Owner input"],
      talksTo: ["manager"],
      mustNot: ["Write the plan, code or tests: the roles do that", "Be replaced by an AI-invented approval"],
      counterpart: ["lead"], counterpartNote: "In 2.x the Owner is the user, who talks only to the Lead." },
    { id: "planner", name: "Planner", flow: "1.x", glyph: "△", color: "--c-planner", frames: [rnd("△"), rnd("▲")],
      sub: "strategic plan",
      purpose: "The strategic thinker. Turns the Owner goal into a checkable plan, then checks the result against the original acceptance.",
      responsibilities: ["Understand the task and its dependencies", "Produce the execution plan against the Owner's acceptance", "Add read-only, cited research when needed", "Return the final plan check against the original acceptance"],
      inputs: ["Bounded verified context from the Manager", "The Owner objective and acceptance", "At the end: verified progress from the Manager"],
      outputs: ["A JSON plan with a readiness answer", "A final plan check, not a rewritten Worker checklist"],
      talksTo: ["manager"],
      mustNot: ["Edit files", "Report to the Owner directly", "Weaken or rewrite the acceptance"],
      counterpart: ["v2planner"], counterpartNote: "In 2.x the Planner is read-only and stops at the packet draft; there is no final plan check." },
    { id: "manager", name: "Manager", flow: "1.x", glyph: "◎", color: "--c-manager", frames: [sq("◎"), sq("◉")],
      sub: "coordinates",
      purpose: "The parent session that coordinates. It supervises, routes and records, and never implements.",
      responsibilities: ["Establish scope and observable acceptance", "Validate every packet before dispatch and on receipt", "Delegate to a fresh Worker, Tester and Reviewer", "Apply an opt-in routing hint and record the choice", "Record accept, reject, rework or escalate from evidence", "Report to the Owner"],
      inputs: ["The Owner goal", "The Planner's plan", "Job reports and Tester and Reviewer evidence"],
      outputs: ["job.assign packets", "task.decision records", "Concise results for the Owner"],
      talksTo: ["owner", "planner", "worker", "tester", "reviewer"],
      mustNot: ["Write application code", "Accept a failed mandatory check", "Simulate a role when delegation is unavailable"],
      counterpart: ["lead"], counterpartNote: "In 2.x the Lead (the main session) does this and dispatches every role." },
    { id: "worker", name: "Worker", flow: "1.x", glyph: "▣", color: "--c-worker", frames: [hvy("▣"), hvy("▤")],
      sub: "implements",
      purpose: "The implementation specialist. Implements one bounded assignment in a fresh context.",
      responsibilities: ["Receive one assignment", "Implement code changes within the assigned scope", "Run developer checks", "Report the candidate, changed files and evidence, then stop editing"],
      inputs: ["One job.assign packet"],
      outputs: ["A JSON job.report with the candidate and changed files"],
      talksTo: ["manager"],
      mustNot: ["Approve its own work", "Change the acceptance criteria", "Work outside the assigned scope"],
      counterpart: ["v2worker"], counterpartNote: "In 2.x the Worker is fresh per attempt and is the only role with Edit and Write." },
    { id: "tester", name: "Tester", flow: "1.x", glyph: "✓", color: "--c-tester", frames: [dsh("✓"), dsh("·")],
      sub: "checks acceptance",
      purpose: "The verification specialist. Independently runs the original acceptance on the exact candidate.",
      responsibilities: ["Check the acceptance criteria", "Run the relevant tests on the exact candidate", "Identify failures", "Record deterministic commands: executable, arguments, working directory, exit code and stdout SHA-256"],
      inputs: ["The candidate reference", "The original acceptance and approved verification strategy"],
      outputs: ["A job.report with objective evidence and command records"],
      talksTo: ["manager"],
      mustNot: ["Repair the product", "Approve the test oracle", "Treat a declaration as proof of determinism"],
      counterpart: ["verifier"], counterpartNote: "In 2.x the Tester and Reviewer are merged into one Verifier." },
    { id: "reviewer", name: "Reviewer", flow: "1.x", glyph: "⊙", color: "--c-reviewer", frames: [rev("⊙"), rev("⊚")],
      sub: "independent review",
      purpose: "The independent assessment. Compares the result with the frozen plan and reruns the evidence itself.",
      responsibilities: ["Compare the frozen plan and criteria, the Worker candidate and the Tester evidence", "Independently rerun the Tester's declared deterministic command", "Normalize CRLF to LF, hash stdout with SHA-256, report both results", "Fail review on a mismatch, keeping both results"],
      inputs: ["The frozen plan and criteria", "The Worker candidate", "The Tester's exact command records"],
      outputs: ["A review report with both results and findings, to the Manager"],
      talksTo: ["manager"],
      mustNot: ["Implement", "Alter the criteria", "Skip the independent rerun"],
      counterpart: ["verifier"], counterpartNote: "In 2.x the Tester and Reviewer are merged into one Verifier." },
    { id: "lead", name: "Lead", flow: "2.x", glyph: "◎", color: "--c-manager", frames: [dbl("◎"), dbl("◉")],
      sub: "main session",
      purpose: "The main session. Talks to the user and dispatches every role, because subagents cannot spawn subagents.",
      responsibilities: ["Understand the task and write 2 to 6 fixed acceptance criteria", "Dispatch the Planner, Worker and Verifier, each in a fresh context", "Run one cf.py command per step: cf.py next names the action", "Retry with a fresh Worker, or escalate at attempt 3"],
      inputs: ["The user's task", "The Planner's packet draft", "The Worker report path and the verdict"],
      outputs: ["packet-aN.json, built and checked by cf.py packet", "The verified result for the user"],
      talksTo: ["owner", "v2planner", "v2worker", "verifier"],
      mustNot: ["Write code when it delegates (one obvious edit is allowed, and the Verifier still checks)", "Play a role itself", "Trust the Planner blindly"],
      counterpart: ["manager"], counterpartNote: "Corresponds to the 1.x Manager." },
    { id: "v2planner", name: "Planner (2.x)", flow: "2.x", glyph: "△", color: "--c-planner", frames: [rnd("△"), rnd("▲")],
      sub: "read-only draft",
      purpose: "Read-only planning. Returns one packet draft for the Lead.",
      responsibilities: ["Draft one JSON packet", "Add route_tags, a tier recommendation and risks", "Raise questions instead of rewording criteria"],
      inputs: ["Objective, why, scope, criteria verbatim, constraints and known files"],
      outputs: ["A packet draft plus route_tags, a tier recommendation and risks"],
      talksTo: ["lead"],
      mustNot: ["Edit files", "Run Bash", "Talk to the user", "Reword the criteria"],
      counterpart: ["planner"], counterpartNote: "Corresponds to the 1.x Planner, without the final plan check." },
    { id: "v2worker", name: "Worker (2.x)", flow: "2.x", glyph: "▣", color: "--c-worker", frames: [hvy("▣"), hvy("▤")],
      sub: "fresh per attempt",
      purpose: "Fresh per attempt, and the only role with Edit and Write.",
      responsibilities: ["Read only its packet", "Implement the smallest complete change", "Run the packet's tests and record real exit codes", "Report status, changed files and commands"],
      inputs: ["One packet path; on a retry, the packet carries prior_failure"],
      outputs: ["A report: status, changed_files, commands with exit codes, blocker"],
      talksTo: ["lead"],
      mustNot: ["Choose models", "Change requirements", "Issue a verdict: cf.py rejects verdict, approved and self_review keys", "Guess when blocked"],
      counterpart: ["worker"], counterpartNote: "Corresponds to the 1.x Worker." },
    { id: "verifier", name: "Verifier", flow: "2.x", glyph: "⊕", color: "--c-reviewer", frames: [ruled("⊕"), ruled("⊙")],
      sub: "the only judge",
      purpose: "The only judge. Reruns the checks itself and has no edit tools.",
      responsibilities: ["Rerun the checks for every criterion", "Return a result with evidence per criterion", "List regressions and corrections (fix, location, repro)"],
      inputs: ["The packet path, the report path and the Planner's risks"],
      outputs: ["A verdict: verdict, criteria with id, result and evidence, commands, regressions, corrections"],
      talksTo: ["lead"],
      mustNot: ["Edit files: it has no Edit or Write tools", "Mark a criterion pass without evidence", "See the plan's reasoning"],
      counterpart: ["tester", "reviewer"], counterpartNote: "Merges the 1.x Tester and Reviewer." }
  ];
  const byId = {};
  AGENTS.forEach((a) => { byId[a.id] = a; });
  const ROLES_1X = ["owner", "planner", "manager", "worker", "tester", "reviewer"];
  const TO_2X = { owner: "owner", planner: "v2planner", manager: "lead", worker: "v2worker", tester: "verifier", reviewer: "verifier" };

  const STAGES = [
    { id: "submit", title: "Task submission", agents: ["owner", "manager"], edge: "Owner ▸ Manager: goal and acceptance",
      summary: "The Owner states the task and what success means. The Manager records scope and acceptance.",
      assignment: "Owner: add a discount option to a receipt application, with three acceptance criteria.",
      input: '"Add a discount option to a receipt application."',
      output: '{ "objective": "Add a discount option to the receipt calculator",\n  "criteria": [\n    { "id": "AC1", "text": "--discount reduces the subtotal by the given percent" },\n    { "id": "AC2", "text": "a negative or above-100 discount is rejected" },\n    { "id": "AC3", "text": "existing receipt tests still pass" } ] }',
      ascii: "OWNER ══▶ objective\n          │ add a discount option to a receipt application\n          ▼\n  ┌ acceptance ─────────────────────────────────────┐\n  │ AC1  --discount reduces the subtotal            │\n  │ AC2  invalid discount values are rejected       │\n  │ AC3  existing receipt tests still pass          │\n  └─────────────────────────────────────────────────┘\n          ▼\n MANAGER  scope: demo/receipt/   acceptance recorded ✓",
      term: [["owner", "Objective received: add a discount option to a receipt application."], ["owner", "Acceptance: AC1 discount applied, AC2 invalid values rejected, AC3 existing tests pass."], ["manager", "Scope and acceptance recorded."]] },
    { id: "plan", title: "Planning", agents: ["planner", "manager"], edge: "Manager ▸ Planner: context  ·  Planner ▸ Manager: plan",
      summary: "The Planner analyzes the task and returns a plan with tasks and dependencies.",
      assignment: "Manager to Planner: produce a plan against AC1 to AC3, read-only.",
      input: '{ "objective": "...", "criteria": ["AC1", "AC2", "AC3"], "context": "demo/receipt/" }',
      output: '{ "readiness": "READY",\n  "tasks": [ { "id": "T1", "do": "parse --discount" },\n             { "id": "T2", "do": "apply discount", "after": ["T1"] },\n             { "id": "T3", "do": "reject invalid values", "after": ["T1"] },\n             { "id": "T4", "do": "tests for AC1-AC3", "after": ["T2", "T3"] } ] }',
      ascii: "PLANNER  analyzing ░░▒▒▓▓██ \n\nplan: discount option                 readiness: READY\n├─ T1  parse the --discount flag\n├─ T2  apply the discount to the subtotal     after T1\n├─ T3  reject invalid values                  after T1\n└─ T4  tests for AC1 to AC3                   after T2, T3\n\ncovers: AC1 ◀ T2   AC2 ◀ T3   AC3 ◀ T4",
      term: [["manager", "Dispatching Planner with bounded context..."], ["planner", "Analyzing task: 4 tasks, 3 dependencies."], ["planner", "Execution plan generated. readiness: READY"]] },
    { id: "coord", title: "Coordination", agents: ["manager"], edge: "Manager ▸ Worker: job.assign",
      summary: "The Manager validates the plan and the assignment packet, then assigns the work to a fresh Worker. The Tester and Reviewer wait for a candidate.",
      assignment: "Manager: validate the job.assign packet, then delegate T1 to T4 to a fresh Worker.",
      input: '{ "plan": "READY", "tasks": ["T1", "T2", "T3", "T4"] }',
      output: '{ "message_type": "job.assign",\n  "recipient": { "role": "worker" },\n  "payload": { "tasks": ["T1", "T2", "T3", "T4"], "scope": "demo/receipt/" } }',
      ascii: "              ┌─────────┐\n              │ MANAGER │  validate packet ✓\n              └────┬────┘\n      ┌────────────┼────────────┐\n      ▼            ▼            ▼\n  [ WORKER ]   [ TESTER ]   [ REVIEWER ]\n  T1 T2 T3 T4   queued       queued\n  fresh         waits for    waits for\n  context       candidate    evidence",
      term: [["manager", "Plan accepted. Validating job.assign packet..."], ["manager", "Assigning implementation task to a fresh Worker."]] },
    { id: "impl", title: "Implementation", agents: ["worker"], edge: "Worker ▸ Manager: job.report",
      summary: "A fresh Worker implements the change inside demo/receipt/ and reports the changed files and its developer checks.",
      assignment: "Worker: implement T1 to T4 in demo/receipt/, run developer checks, report.",
      input: '{ "message_type": "job.assign", "payload": { "tasks": ["T1", "T2", "T3", "T4"] } }',
      output: '{ "message_type": "job.report",\n  "payload": { "changed_files": ["receipt_calculator.py", "test_receipt.py"],\n               "candidate_ref": { "sha256": "<64 hex>" } } }',
      ascii: "$ edit demo/receipt/receipt_calculator.py\n+ def apply_discount(subtotal, percent):\n+     return subtotal * (100 - percent) / 100\n+\n+ parser.add_argument(\"--discount\", type=float, default=0)\n+ total = apply_discount(subtotal, args.discount)\n\n$ edit demo/receipt/test_receipt.py\n+ def test_discount_reduces_subtotal(self): ...\n\nreport ▸ 2 files changed, developer checks run",
      term: [["worker", "Implementation started. scope: demo/receipt/"], ["worker", "apply_discount() added, --discount flag wired."], ["worker", "job.report sent: 2 files changed."]] },
    { id: "test", title: "Testing", agents: ["tester", "worker", "manager"], edge: "Tester ▸ Manager: evidence  ·  rework ▸ fresh Worker",
      summary: "The Tester runs the acceptance on the exact candidate. AC2 fails. The Manager sends rework to a fresh Worker under the same criteria, and the Tester passes the fixed candidate.",
      assignment: "Tester: run AC1 to AC3 on the exact candidate and record deterministic commands. Then, after rework, run them again.",
      input: '{ "candidate_ref": { "sha256": "<64 hex>" }, "criteria": ["AC1", "AC2", "AC3"] }',
      output: '{ "attempt": 1, "AC2": "FAIL: -5 accepted" }\n{ "attempt": 2, "AC1": "pass", "AC2": "pass", "AC3": "pass",\n  "deterministic_commands": [ { "exit_code": 0, "stdout_sha256": "<64 hex>" } ] }',
      ascii: "attempt 1 ─ TESTER  python -m unittest discover -s demo/receipt\n  AC1  ✓ pass\n  AC2  ✗ FAIL   --discount -5 was accepted\n  AC3  ✓ pass\n\nMANAGER ▸ rework: fresh Worker, same criteria\nWORKER  + if not 0 <= percent <= 100: raise ValueError(...)\n\nattempt 2 ─ TESTER\n  AC1  ✓ pass\n  AC2  ✓ pass\n  AC3  ✓ pass      exit 0   stdout sha256 recorded",
      term: [["tester", "Running acceptance checks on the exact candidate..."], ["tester", "AC2 FAIL: --discount -5 was accepted."], ["manager", "Rework: fresh Worker, same criteria."], ["worker", "Validation added. job.report sent."], ["tester", "AC1 pass, AC2 pass, AC3 pass. exit 0."]] },
    { id: "review", title: "Independent review", agents: ["reviewer"], edge: "Reviewer ▸ Manager: review report",
      summary: "The Reviewer compares the frozen plan, the candidate and the Tester's evidence, independently reruns the Tester's deterministic command, and compares the stdout hashes.",
      assignment: "Reviewer: compare plan, candidate and evidence; rerun the declared command without a shell alias.",
      input: '{ "frozen_plan": "...", "candidate_ref": "...",\n  "tester_command": { "command": "python", "args": ["-m", "unittest", "discover", "-s", "demo/receipt"] } }',
      output: '{ "rerun": { "exit_code": 0, "stdout_sha256": "<64 hex>" },\n  "matches_tester": true,\n  "findings": [ "none blocking", "note: rounding of discounted totals is not specified" ] }',
      ascii: "REVIEWER  independent review\n\n  plan      ✓ AC1 AC2 AC3 covered\n  candidate ✓ matches the reported files\n  evidence  ✓ Tester command records present\n\n  rerun  python -m unittest discover -s demo/receipt\n  tester  sha256 9f3a…c1   exit 0\n  rerun   sha256 9f3a…c1   exit 0   ▸ match (repeatable)\n\n  findings: none blocking · note: rounding unspecified",
      term: [["reviewer", "Independent review initiated."], ["reviewer", "Rerunning the Tester's deterministic command..."], ["reviewer", "stdout SHA-256 matches the Tester's record."], ["reviewer", "Findings: none blocking."]] },
    { id: "done", title: "Completion", agents: ["manager", "planner", "owner"], edge: "Manager ▸ Planner ▸ Owner: results with evidence",
      summary: "The Manager records the decision from evidence, the Planner checks the result against the original acceptance, and the Owner receives a concise result with the evidence.",
      assignment: "Manager: record task.decision; Planner: final check against the original acceptance; Manager: report to the Owner.",
      input: '{ "tester": "pass", "reviewer": "match, none blocking" }',
      output: '{ "task.decision": "accept",\n  "plan.check": { "AC1": "met", "AC2": "met", "AC3": "met" },\n  "to_owner": "Discount option added; evidence attached." }',
      ascii: "MANAGER   task.decision ▸ accept\n  │\n  ▼\nPLANNER   plan.check vs original acceptance\n          AC1 met · AC2 met · AC3 met\n  │\n  ▼\nOWNER     ◆ result received\n          evidence: test command, both hashes, review report\n\n[■■■■■■■] complete",
      term: [["manager", "task.decision: accept."], ["planner", "plan.check against original acceptance: met."], ["manager", "Execution completed. Result sent to the Owner."]] }
  ];

  /* ---------- Store ---------- */

  const state = { stage: 0, playing: false, selectedAgent: null, finished: false, flow: "v1", highlight: [], why: "without", tag: null, feature: 0, demo: 0, focus: null, follow: true, termPaused: false };
  const subs = [];
  const store = {
    state,
    subscribe(fn) { subs.push(fn); },
    set(patch) { const prev = Object.assign({}, state); Object.assign(state, patch); subs.forEach((fn) => fn(state, prev)); }
  };

  /* ---------- Scheduler: every timed animation goes through here ---------- */

  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  let reduced = mq.matches;
  const visible = {};
  const jobs = {};
  const sched = {
    // step() returns false when the animation is finished. inReduced: allowed to tick under reduced motion (user-started playback only).
    add(name, section, ms, step, inReduced) { jobs[name] = { section, ms, step, inReduced: !!inReduced, want: false, id: null }; },
    start(name) { jobs[name].want = true; sync(jobs[name]); },
    stop(name) { jobs[name].want = false; sync(jobs[name]); },
    restart(name) { sched.stop(name); sched.start(name); }
  };
  function allowed(j) { return j.want && !!visible[j.section] && !document.hidden && (!reduced || j.inReduced); }
  function sync(j) {
    if (allowed(j)) { if (j.id === null) arm(j); }
    else if (j.id !== null) { clearTimeout(j.id); j.id = null; }
  }
  function arm(j) {
    j.id = setTimeout(() => {
      j.id = null;
      if (j.step() === false) j.want = false;
      sync(j);
    }, typeof j.ms === "function" ? j.ms() : j.ms);
  }
  function syncAll() {
    Object.keys(jobs).forEach((n) => sync(jobs[n]));
    document.querySelectorAll("main > section").forEach((s) => s.classList.toggle("live", !!visible[s.id] && !document.hidden && !reduced));
  }

  /* ---------- Helpers ---------- */

  const $ = (id) => document.getElementById(id);
  function el(tag, attrs, kids) {
    const n = document.createElement(tag);
    Object.keys(attrs || {}).forEach((k) => {
      if (k === "text") n.textContent = attrs[k];
      else if (k === "cls") n.className = attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach((c) => c != null && n.append(c));
    return n;
  }
  function setText(node, s) { if (node.nodeValue !== s) node.nodeValue = s; }
  function textNode(parent) { const t = document.createTextNode(""); parent.textContent = ""; parent.append(t); return t; }
  const live = $("live");
  const announce = (s) => { live.textContent = s; };
  const stageAgents = (s) => STAGES[s.stage].agents;
  const smooth = () => (reduced ? "auto" : "smooth");

  function agentButton(id, cls, label) {
    const a = byId[id];
    const b = el("button", { type: "button", cls: cls || "node", "data-agent": id, style: "--c: var(" + a.color + ")" }, [
      el("span", { cls: "node-art", "aria-hidden": "true", text: a.frames[0] }),
      el("span", { cls: "node-name", text: label || a.name }),
      el("span", { cls: "node-sub", text: a.sub })
    ]);
    return b;
  }

  /* ---------- Hub diagram (architecture, simulation) ---------- */

  const LAYOUTS = {
    "v1": { hub: "manager", nodes: [["owner", 1, 2], ["planner", 2, 1], ["manager", 2, 2], ["worker", 2, 3], ["reviewer", 3, 1], ["tester", 3, 3]] },
    "v2": { hub: "lead", nodes: [["owner", 1, 2, "User (Owner)"], ["v2planner", 2, 1, "Planner"], ["lead", 2, 2], ["v2worker", 2, 3, "Worker"], ["verifier", 3, 2]] }
  };
  const SVGNS = "http://www.w3.org/2000/svg";
  function buildHub(container, flow) {
    const L = LAYOUTS[flow];
    container.textContent = "";
    const svg = document.createElementNS(SVGNS, "svg");
    svg.setAttribute("viewBox", "0 0 300 300");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "spokes");
    const hub = L.nodes.find((n) => n[0] === L.hub);
    const cx = (hub[2] - 0.5) * 100, cy = (hub[1] - 0.5) * 100;
    L.nodes.forEach((n) => {
      if (n[0] === L.hub) return;
      const line = document.createElementNS(SVGNS, "line");
      line.setAttribute("x1", cx); line.setAttribute("y1", cy);
      line.setAttribute("x2", (n[2] - 0.5) * 100); line.setAttribute("y2", (n[1] - 0.5) * 100);
      line.setAttribute("data-to", n[0]);
      line.setAttribute("class", "spoke");
      line.setAttribute("vector-effect", "non-scaling-stroke");
      svg.append(line);
    });
    container.append(svg);
    L.nodes.forEach((n) => {
      const b = agentButton(n[0], "node", n[3]);
      b.style.gridRow = n[1]; b.style.gridColumn = n[2];
      if (n[0] === L.hub) b.classList.add("is-hub");
      container.append(b);
    });
  }

  /* ---------- Role panel (one instance) ---------- */

  const panel = $("role-panel");
  let opener = null;
  function selectAgent(id, from) {
    if (!panel.contains(from)) opener = from;
    if (!panel.open && state.selectedAgent) store.set({ selectedAgent: null }); // the dialog close event is async
    store.set({ selectedAgent: id });
  }
  function fillPanel(a) {
    $("rp-art").textContent = a.frames[0];
    $("rp-title").textContent = a.name;
    $("rp-flow").textContent = (a.flow === "1.x" ? "1.x role chain" : "2.x plugin flow") + " · " + a.sub;
    panel.style.setProperty("--c", "var(" + a.color + ")");
    const list = (items) => el("ul", null, items.map((t) => el("li", { text: t })));
    const refs = (ids) => el("p", { cls: "chips" }, ids.map((id) => el("button", { type: "button", cls: "ref", "data-agent": id, text: byId[id].name })));
    const field = (title, body) => el("div", { cls: "field" }, [el("h3", { text: title }), body]);
    const body = $("rp-body");
    body.textContent = "";
    body.append(
      field("Purpose", el("p", { text: a.purpose })),
      field("Responsibilities", list(a.responsibilities)),
      field("Receives (inputs)", list(a.inputs)),
      field("Produces (outputs)", list(a.outputs)),
      field("Communicates with", refs(a.talksTo)),
      field("Must not", list(a.mustNot)),
      field(a.flow === "1.x" ? "2.x counterpart" : "1.x counterpart", el("div", null, [el("p", { text: a.counterpartNote }), refs(a.counterpart)]))
    );
    body.append(el("p", { cls: "caption", text: "Role descriptions paraphrase the repository's SKILL.md files and docs/councilflow-2.0.md." }));
  }
  panel.addEventListener("close", () => {
    if (state.selectedAgent) store.set({ selectedAgent: null });
    if (opener && document.contains(opener)) opener.focus();
  });

  /* ---------- Intro ---------- */

  const introChain = $("intro-chain");
  const introNodes = ROLES_1X.map((id, i) => {
    const li = el("li", { cls: "chain-item" });
    const b = agentButton(id, "node node-intro");
    const art = textNode(b.querySelector(".node-art"));
    li.append(b);
    let conn = null;
    if (i < ROLES_1X.length - 1) { const c = el("span", { cls: "conn", "aria-hidden": "true" }); conn = textNode(c); li.append(c); }
    introChain.append(li);
    return { li, art, conn, a: byId[id] };
  });
  const INTRO_END = ROLES_1X.length * 4 + 2;
  const CONN = ["····", "─···", "──··", "───▸"];
  let introStep = 0;
  function renderIntro(s) {
    introNodes.forEach((n, i) => {
      const base = i * 4;
      n.li.classList.toggle("shown", s >= base);
      const active = s >= base + 1 && s <= base + 3 && s < INTRO_END;
      n.li.classList.toggle("on", active);
      setText(n.art, n.a.frames[active ? 1 : 0]);
      if (n.conn) setText(n.conn, CONN[Math.max(0, Math.min(3, s - base - 1))]);
    });
    introChain.classList.toggle("done", s >= INTRO_END);
  }
  sched.add("intro", "intro", 100, () => { introStep++; renderIntro(introStep); return introStep < INTRO_END; });
  function playIntro() {
    if (reduced) { introStep = INTRO_END; renderIntro(introStep); return; }
    introStep = 0; renderIntro(0); sched.restart("intro");
  }

  /* ---------- Architecture ---------- */

  const arch = $("arch-diagram");
  function renderArchFlow() {
    buildHub(arch, state.flow);
    arch.classList.toggle("flow-v2", state.flow === "v2");
    $("arch-caption").textContent = state.flow === "v1"
      ? "1.x: the parent Manager coordinates; every handoff goes through it. Conceptual diagram."
      : "2.x: the Lead dispatches every role and forwards the Worker's report path to the Verifier. Tester and Reviewer are merged into the Verifier. Conceptual diagram.";
    document.querySelectorAll('[data-act="flow"]').forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.flow === state.flow)));
  }

  /* ---------- Simulation ---------- */

  const jumps = $("sim-jumps");
  STAGES.forEach((st, i) => {
    jumps.append(el("li", null, [el("button", { type: "button", "data-act": "jump", "data-stage": String(i) }, [
      el("span", { cls: "mono", text: String(i + 1) }), el("span", { text: st.title })])]));
  });
  buildHub($("sim-diagram"), "v1");
  const simAscii = textNode($("sim-ascii"));
  let simPos = 0;
  sched.add("simtype", "simulation", 40, () => {
    const full = STAGES[state.stage].ascii;
    simPos = Math.min(full.length, simPos + 6);
    setText(simAscii, full.slice(0, simPos));
    return simPos < full.length;
  });
  function startSimType() {
    simPos = 0;
    if (reduced) { setText(simAscii, STAGES[state.stage].ascii); sched.stop("simtype"); return; }
    setText(simAscii, ""); sched.restart("simtype");
  }
  // One timer for auto-advance; it waits for the typed output plus a pause.
  sched.add("sim", "simulation", () => (reduced ? 4000 : 1800 + Math.ceil(STAGES[state.stage].ascii.length / 6) * 40), () => {
    if (state.stage >= STAGES.length - 1) { store.set({ playing: false, finished: true }); return false; }
    const next = state.stage + 1;
    store.set(next === STAGES.length - 1 ? { stage: next, playing: false, finished: true } : { stage: next });
    return state.playing;
  }, true);

  function renderDetails(st) {
    const body = $("sim-detail-body");
    body.textContent = "";
    const block = (label, txt) => el("div", { cls: "sample" }, [el("p", { cls: "mono sample-label", text: label }), el("pre", { cls: "ascii" }, [el("code", { text: txt })])]);
    body.append(el("p", null, [el("b", { text: "Assignment. " }), document.createTextNode(st.assignment)]),
      block("input (illustrative)", st.input), block("output (illustrative)", st.output));
  }

  /* ---------- Why ---------- */

  const JOBS = [["understand the task", "MANAGER", "scope and acceptance"], ["plan the implementation", "PLANNER", "the plan"], ["write the code", "WORKER", "the code"], ["test its own work", "TESTER", "independent tests"], ["review its own decisions", "REVIEWER", "independent review"]];
  function whyArt(k) {
    const pad = (s, n) => s + " ".repeat(Math.max(0, n - s.length));
    const lines = [(k === 5 ? "┌─ COORDINATED ROLES " : "┌─ ONE AGENT ").padEnd(30, "─") + "┐"];
    JOBS.forEach((j, i) => {
      const left = i < k ? "│ · handed off              " : "│ ▸ " + pad(j[0], 25);
      lines.push(pad(left, 30) + "│" + (i < k ? " ──▸ [" + pad(j[1] + "]", 9) + " " + j[2] : ""));
    });
    lines.push("└" + "─".repeat(29) + "┘");
    const load = 5 - k;
    lines.push(" load " + "▓".repeat(load * 3) + "░".repeat(k * 3) + (load >= 4 ? "  overloaded" : load === 0 ? "  split by role" : ""));
    return lines.join("\n");
  }
  const whyText = textNode($("why-ascii"));
  let whyK = 0;
  sched.add("why", "why", 140, () => {
    const target = state.why === "with" ? 5 : 0;
    whyK += whyK < target ? 1 : -1;
    setText(whyText, whyArt(whyK));
    return whyK !== target;
  });
  function renderWhy() {
    const target = state.why === "with" ? 5 : 0;
    document.querySelectorAll('[data-act="why"]').forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.why === state.why)));
    $("why-without").classList.toggle("dim", state.why === "with");
    $("why-with").classList.toggle("dim", state.why === "without");
    $("why-alt").textContent = state.why === "with"
      ? "Drawing: the five jobs are handed off to the Manager, Planner, Worker, Tester and Reviewer, and the load meter empties."
      : "Drawing: one agent box holds all five jobs and its load meter is full.";
    if (reduced || whyK === target) { whyK = target; setText(whyText, whyArt(whyK)); sched.stop("why"); }
    else sched.start("why");
  }

  /* ---------- Routing ---------- */

  const ROUTER = {
    "small bug fix": { route: "simple_change", floor: "sonnet / medium", verifier: "sonnet / medium" },
    "multi file feature": { route: "standard_feature", floor: "sonnet / high", verifier: "sonnet / high" },
    "data migration": { route: "high_risk", floor: "opus / medium", verifier: "opus / high" },
    "difficult algorithm": { route: "hard_reasoning", floor: "opus / high", verifier: "opus / high" },
    "make the page prettier": null
  };
  const pathItems = Array.from($("route-path").children);
  let routeLit = -1;
  function routeOut(tag) {
    const r = ROUTER[tag];
    const fmt = (t) => { const p = t.split(" / "); return '{"model": "' + p[0] + '", "effort": "' + p[1] + '"}'; };
    return "$ cf.py route \"" + tag + "\"\n" + (r
      ? '{"status": "MATCHED", "route": "' + r.route + '", "confidence": 1.0,\n "worker_floor": ' + fmt(r.floor) + ',\n "verifier": ' + fmt(r.verifier) + "}\n▸ Worker = max(Planner recommendation, " + r.floor + "); Verifier = " + r.verifier
      : '{"status": "NO_MATCH", "route": "unclassified", "confidence": 0.0,\n "worker_floor": null, "verifier": null}\n▸ the Lead uses the Planner recommendation alone') +
      "\n(example from routes.json cf2-tiers-v1, editable configuration, not a universal default)";
  }
  function paintRoute() {
    const tag = state.tag, r = tag ? ROUTER[tag] : undefined;
    pathItems.forEach((li) => {
      const step = Number(li.dataset.step), br = li.dataset.branch;
      const onBranch = !br || (r ? br === "match" : br === "nomatch");
      li.classList.toggle("lit", tag != null && onBranch && step <= routeLit);
      li.classList.toggle("off", tag != null && !onBranch);
    });
    document.querySelectorAll("[data-route]").forEach((i) => i.classList.toggle("lit", tag != null && routeLit >= 2 && i.dataset.route === (r ? r.route : "NO_MATCH")));
  }
  sched.add("route", "routing", 380, () => { routeLit++; paintRoute(); return routeLit < 4; });
  function renderRoute() {
    const tag = state.tag;
    document.querySelectorAll('[data-act="route"]').forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tag === tag)));
    if (!tag) return;
    const r = ROUTER[tag];
    $("rp-tag").textContent = '"' + tag + '"' + (r ? "" : " (off-vocabulary)");
    $("rp-tiers").textContent = r ? "Worker floor " + r.floor + ", Verifier " + r.verifier + " (example from routes.json cf2-tiers-v1, editable)" : "not set";
    $("route-out").textContent = routeOut(tag);
    announce(r ? "Router: " + tag + " matched " + r.route + "." : "Router: " + tag + " returned NO_MATCH; the Planner recommendation is used alone.");
    if (reduced) { routeLit = 4; paintRoute(); sched.stop("route"); }
    else { routeLit = -1; paintRoute(); sched.restart("route"); }
  }

  /* ---------- Features ---------- */

  const FEATURES = [
    { id: "roles", title: "Role specialization", status: "Implemented", roles: ROLES_1X,
      text: "Each role has one job and a list of things it must not do. In 2.x the tool lists in agent frontmatter enforce it: only the Worker has Edit and Write, and a test checks the lists. In 1.x the boundaries are role policy given to native subagents.",
      demo: "Let the Worker approve itself",
      art: ["WORKER report\n{ \"status\": \"done\",\n  \"changed_files\": [\"receipt_calculator.py\"] }\n\n           ▸ accepted for verification", "WORKER report\n{ \"status\": \"done\", \"approved\": true }\n\ncf.py check-report ✗ rejected\n  a report may not carry verdict, approved or self_review"],
      alt: ["A normal Worker report is accepted for verification.", "A report that approves itself is rejected by cf.py check-report."] },
    { id: "coord", title: "Agent coordination", status: "Implemented", roles: ["manager", "owner"],
      text: "One coordinator owns every handoff. The 1.x Manager validates each packet before dispatch and on receipt. The 2.x Lead runs cf.py next, which reads the run files and names exactly one next action.",
      demo: "Ask cf.py next again",
      art: ["$ cf.py next RUNDIR\n▸ plan               no packet yet", "$ cf.py next RUNDIR\n▸ dispatch_worker    packet-a1.json is valid", "$ cf.py next RUNDIR\n▸ dispatch_verifier  report-a1.json is valid", "$ cf.py next RUNDIR\n▸ done               verdict-a1.json: PASS"],
      alt: ["Next action: plan.", "Next action: dispatch the Worker.", "Next action: dispatch the Verifier.", "Next action: done."] },
    { id: "decomp", title: "Task decomposition", status: "Implemented", roles: ["planner"],
      text: "The Planner turns a goal into tasks with dependencies before any code is written. The 1.x plan contract rejects unknown dependencies and cycles. The 2.x Planner returns one packet draft with route_tags, a tier recommendation and risks.",
      demo: "Expand the plan",
      art: ["goal: add a discount option", "goal: add a discount option\n├─ T1 parse --discount\n├─ T2 apply discount\n├─ T3 reject invalid values\n└─ T4 tests", "goal: add a discount option\n├─ T1 parse --discount\n├─ T2 apply discount ◀ T1\n├─ T3 reject invalid ◀ T1\n└─ T4 tests          ◀ T2, T3\ncycle check ✓  unknown deps ✓"],
      alt: ["A goal with no plan yet.", "The goal split into four tasks.", "Tasks with dependencies, checked for cycles and unknown references."] },
    { id: "routing", title: "Model routing", status: "Implemented", roles: ["manager"],
      text: "In 2.x a deterministic router turns the Planner's route_tags into a Worker floor and a Verifier tier. In 1.x it is an opt-in hint, off by default. Tier values come from editable configuration.",
      demo: "Lower the Worker below the floor",
      art: ["Planner recommends   sonnet / medium\nrouter floor         sonnet / high\n▸ cf.py packet raises the Worker to the floor", "Planner lowers the Worker, no override_reason\n▸ cf.py check-packet ✗ rejected\n\nwith worker.override_reason ▸ allowed, and recorded"],
      alt: ["A recommendation below the floor is raised to the floor.", "Lowering the Worker without an override reason is rejected."] },
    { id: "verify", title: "Verification", status: "Implemented", roles: ["tester"],
      text: "Checks run on the exact candidate, by a role that did not write it. In 2.x a PASS is valid only if every criterion passes with evidence and there are no regressions.",
      demo: "Submit a PASS with one criterion unverified",
      art: ["verdict PASS\n  AC1 pass  evidence ✓\n  AC2 pass  evidence ✓\n  regressions []\n▸ valid", "verdict PASS\n  AC1 pass        evidence ✓\n  AC2 unverified\n▸ invalid: the Lead re-dispatches the Verifier"],
      alt: ["A PASS with evidence for every criterion is valid.", "A PASS with an unverified criterion is invalid."] },
    { id: "review", title: "Independent review", status: "Implemented", roles: ["reviewer"],
      text: "The 1.x Reviewer reruns the Tester's declared deterministic command itself, normalizes CRLF to LF, hashes stdout with SHA-256 and compares. Matching proves repeatability for that command, nothing more.",
      demo: "Rerun with a different result",
      art: ["tester  sha256 9f3a…c1  exit 0\nrerun   sha256 9f3a…c1  exit 0\n▸ match: repeatable for this command", "tester  sha256 9f3a…c1  exit 0\nrerun   sha256 47be…0d  exit 1\n▸ mismatch: both results kept, review fails"],
      alt: ["Matching hashes: the command is repeatable.", "Mismatched hashes: both results are kept and review fails."] },
    { id: "visibility", title: "Execution visibility", status: "Implemented", roles: ["manager"],
      text: "Every handoff is a file you can read. 2.x writes packets, reports and verdicts under .councilflow/v2/ and events to runs.jsonl, with a live dashboard script. 1.x has a read-only run board.",
      demo: "Tail the run log",
      art: ["runs.jsonl\n{\"task_id\": \"discount\", \"event\": \"start\"}", "runs.jsonl\n{\"task_id\": \"discount\", \"event\": \"start\"}\n{\"task_id\": \"discount\", \"event\": \"dispatch\", \"role\": \"worker\", \"attempt\": 1}\n{\"task_id\": \"discount\", \"event\": \"verdict\", \"attempt\": 1, \"verdict\": \"PASS\"}\n{\"task_id\": \"discount\", \"event\": \"end\", \"outcome\": \"verified\"}"],
      alt: ["The log holds a start event.", "The log holds start, dispatch, verdict and end events (illustrative values)."] },
    { id: "resources", title: "Resource use", status: "Experimental", roles: ["manager", "planner", "reviewer"],
      text: "The size gate skips the Planner when every criterion is a command and the task names at most 3 files. cf.py check runs the commands, but the independent Verifier still judges them; the 2.2 shortcut that let the check replace the Verifier is removed. Measuring any saving is a design goal (Planned); none has been measured, and extra verification can cost more.",
      demo: "Make every criterion a command",
      art: ["criteria: some prose\nLEAD ▸ PLANNER ▸ WORKER ▸ VERIFIER", "criteria: all commands, 2 files\nLEAD ▸ ······· ▸ WORKER ▸ cf.py check ▸ VERIFIER\n        (skipped)                       (still judges)"],
      alt: ["With prose criteria every role is dispatched.", "With command-only criteria and few files, the Planner is skipped; cf.py check runs and the Verifier still judges."] },
    { id: "extend", title: "Extensibility", status: "Experimental", roles: ["manager", "worker"],
      text: "routes.json is editable configuration. In 2.x, Codebase Memory, Headroom, the Aurelio router and the role skills are mandatory where the registry applies them; a missing one blocks the role instead of falling back. 2.x is a Claude Code plugin; Codex support for 2.x is a possible future extension.",
      demo: "Add a phrase to routes.json",
      art: ["routes.json  simple_change\n  examples: single file edit, small bug fix, typo or rename, ...", "routes.json  simple_change\n  examples: single file edit, small bug fix, typo or rename, ...,\n            + \"your own phrase\"\n▸ the router matches it on the next run"],
      alt: ["The simple_change examples in routes.json.", "A new example phrase added to the editable config."] }
  ];
  const STATUS_CLS = { Implemented: "chip-impl", Experimental: "chip-exp", Planned: "chip-plan", Illustrative: "chip-ill" };
  const featList = $("feat-list");
  FEATURES.forEach((f, i) => {
    featList.append(el("li", null, [el("button", { type: "button", "data-act": "feature", "data-feature": String(i), "aria-pressed": "false" }, [
      el("span", { cls: "mono", text: String(i + 1).padStart(2, "0") }), el("span", { text: f.title })])]));
  });
  const featMap = $("feat-map");
  ROLES_1X.forEach((id) => featMap.append(agentButton(id, "mini-node")));
  function renderFeature() {
    const f = FEATURES[state.feature], d = state.demo % f.art.length;
    document.querySelectorAll('[data-act="feature"]').forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.feature) === state.feature)));
    $("feat-title").textContent = f.title;
    const chip = $("feat-status");
    chip.textContent = f.status; chip.className = "chip " + STATUS_CLS[f.status];
    $("feat-ascii").textContent = f.art[d];
    $("feat-alt").textContent = "Drawing (illustrative): " + f.alt[d];
    $("feat-text").textContent = f.text;
    $("feat-demo").textContent = f.demo + " (" + (d + 1) + "/" + f.art.length + ")";
  }

  /* ---------- Terminal ---------- */

  const termLog = $("term-log"), termTag = $("term-tag"), termTyping = textNode($("term-typing"));
  const allLines = [];
  STAGES.forEach((st, si) => st.term.forEach((l) => allLines.push({ role: l[0], text: l[1], stage: si })));
  const term = { queue: [], cur: null, pos: 0, shownStage: 0 };
  const tagOf = (l) => "[" + l.role.toUpperCase() + "]";
  function appendLine(l) {
    termLog.append(el("div", { cls: "tl" }, [el("span", { cls: "tt", style: "--c: var(" + byId[l.role].color + ")", text: tagOf(l) }), document.createTextNode(" " + l.text)]));
    term.shownStage = l.stage;
    termLog.parentNode.scrollTop = termLog.parentNode.scrollHeight;
  }
  function clearCur() { term.cur = null; term.pos = 0; termTag.textContent = ""; setText(termTyping, ""); }
  function termMeter() {
    const s = state.follow ? state.stage : term.shownStage;
    $("term-meter").textContent = " [" + "■".repeat(s + 1) + "□".repeat(STAGES.length - s - 1) + "] " + STAGES[s].title.toLowerCase();
    $("term-mode").textContent = (state.follow ? "Sync to simulation: showing the stream up to stage " + (state.stage + 1) + ", " + STAGES[state.stage].title + "." : "Standalone: playing the whole stream on its own.") +
      (reduced ? " Reduced motion: lines appear whole; after Replay, Step reveals them one at a time." : state.termPaused ? " Paused." : "");
  }
  function termKick() {
    if ((term.queue.length || term.cur) && !state.termPaused && !reduced) sched.start("term"); else sched.stop("term");
    termMeter();
  }
  function termLoad(fromReplay) {
    sched.stop("term");
    clearCur();
    termLog.textContent = "";
    const done = state.follow ? allLines.filter((l) => l.stage < state.stage) : [];
    term.queue = state.follow ? allLines.filter((l) => l.stage === state.stage) : allLines.slice();
    done.forEach(appendLine);
    if (!done.length) term.shownStage = state.follow ? state.stage : 0;
    if (reduced && !fromReplay) { term.queue.forEach(appendLine); term.queue = []; }
    termKick();
  }
  function termStepWhole() {
    if (term.cur) { appendLine(term.cur); clearCur(); }
    else if (term.queue.length) appendLine(term.queue.shift());
    termKick();
  }
  sched.add("term", "terminal", 40, () => {
    if (!term.cur) {
      if (!term.queue.length) return false;
      term.cur = term.queue.shift(); term.pos = 0;
      termTag.textContent = tagOf(term.cur) + " ";
      termTag.style.setProperty("--c", "var(" + byId[term.cur.role].color + ")");
      term.shownStage = term.cur.stage; termMeter();
    }
    term.pos += 3;
    setText(termTyping, term.cur.text.slice(0, term.pos));
    if (term.pos >= term.cur.text.length) { appendLine(term.cur); clearCur(); return term.queue.length > 0; }
    return true;
  });

  /* ---------- Big picture ---------- */

  function buildBig() {
    const big = $("big");
    const strip = el("ol", { cls: "big-stages", "aria-label": "Stages" });
    STAGES.forEach((st, i) => strip.append(el("li", null, [el("button", { type: "button", "data-act": "jump", "data-stage": String(i), text: (i + 1) + " " + st.title })])));
    const row = el("ol", { cls: "big-row", "aria-label": "Roles, in order" });
    ROLES_1X.forEach((id, i) => {
      const li = el("li", null, [agentButton(id, "node node-big")]);
      if (i < ROLES_1X.length - 1) li.append(el("span", { cls: "flow-conn", "aria-hidden": "true", text: "──▸" }));
      row.append(li);
    });
    const loops = el("div", { cls: "big-loops" }, [
      el("p", { cls: "loop loop-route" }, [el("span", { cls: "mono", text: "◎ routing layer " }), document.createTextNode("opt-in hint for the Manager in 1.x; Worker floor and Verifier tier in 2.x. "), el("a", { href: "#routing", text: "How routing works" })]),
      el("p", { cls: "loop loop-retry" }, [el("span", { cls: "mono", text: "↺ review loop " }), document.createTextNode("FAIL: a fresh Worker, the same criteria, the corrections only; escalate at attempt 3 in 2.x. "), el("a", { href: "#dd-retry", text: "Retry rules" })]),
      el("p", { cls: "loop loop-return" }, [el("span", { cls: "mono", text: "◂ return path " }), document.createTextNode("Reviewer ▸ Manager ▸ Planner ▸ Owner, with evidence.")])
    ]);
    big.append(strip, row, loops);
  }
  buildBig();

  /* ---------- Subscribers: every view renders from the store ---------- */

  function paintActive(s) {
    const active = stageAgents(s), active2 = active.map((id) => TO_2X[id]);
    const on = (id) => active.includes(id) || active2.includes(id);
    document.querySelectorAll(".stage-view [data-agent]").forEach((b) => b.classList.toggle("active", on(b.dataset.agent)));
    document.querySelectorAll(".spoke").forEach((ln) => ln.classList.toggle("active", on(ln.getAttribute("data-to"))));
  }
  function renderStage(s, quiet) {
    const st = STAGES[s.stage], active = stageAgents(s);
    document.querySelectorAll('[data-act="jump"]').forEach((b) => {
      const on = Number(b.dataset.stage) === s.stage;
      if (on) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
      b.classList.toggle("past", Number(b.dataset.stage) < s.stage);
    });
    paintActive(s);
    $("sim-progress").value = s.stage + 1;
    $("sim-count").textContent = "Stage " + (s.stage + 1) + " of " + STAGES.length;
    $("sim-title").textContent = (s.stage + 1) + " / " + st.title;
    $("sim-edge").textContent = st.edge;
    $("sim-text").textContent = st.summary;
    $("big").classList.toggle("retrying", st.id === "test");
    renderDetails(st);
    $("dd-map").textContent = "Diagrams now at stage " + (s.stage + 1) + ", " + st.title + ".";
    startSimType();
    if (!quiet) announce("Stage " + (s.stage + 1) + " of " + STAGES.length + ": " + st.title + ". Active: " + active.map((id) => byId[id].name).join(", ") + ". " + st.summary);
  }
  function renderControls(s) {
    $("sim-play").disabled = s.playing;
    $("sim-pause").disabled = !s.playing;
    $("sim-prev").disabled = s.stage === 0;
    $("sim-next").disabled = s.stage === STAGES.length - 1;
    $("sim-play").textContent = s.finished ? "Play again" : "Play";
  }
  function renderHighlight(s) {
    document.querySelectorAll(".hl-view [data-agent]").forEach((b) => b.classList.toggle("hl", s.highlight.includes(b.dataset.agent)));
    document.querySelectorAll(".focus-view [data-agent]").forEach((b) => b.classList.toggle("hl", b.dataset.agent === s.focus));
  }

  store.subscribe((s, p) => {
    if (s.stage !== p.stage) { renderStage(s); if (s.follow) termLoad(); }
    if (s.playing !== p.playing) { if (s.playing) sched.start("sim"); else sched.stop("sim"); }
    if (s.playing !== p.playing || s.stage !== p.stage || s.finished !== p.finished) renderControls(s);
    if (s.flow !== p.flow) { renderArchFlow(); paintActive(s); renderHighlight(s); }
    if (s.highlight !== p.highlight || s.focus !== p.focus) renderHighlight(s);
    if (s.why !== p.why) renderWhy();
    if (s.tag !== p.tag) renderRoute();
    if (s.feature !== p.feature || s.demo !== p.demo) renderFeature();
    if (s.follow !== p.follow) { const b = $("term-follow"); b.setAttribute("aria-pressed", String(s.follow)); b.textContent = "Follow simulation: " + (s.follow ? "on" : "off"); termLoad(); }
    if (s.termPaused !== p.termPaused) { $("term-pause").textContent = s.termPaused ? "Resume" : "Pause"; termKick(); }
    if (s.selectedAgent !== p.selectedAgent) {
      if (s.selectedAgent) { fillPanel(byId[s.selectedAgent]); if (!panel.open) panel.showModal(); panel.scrollTop = 0; }
      else if (panel.open) panel.close();
    }
  });

  /* ---------- Event delegation ---------- */

  const ACTIONS = {
    play: () => store.set(state.finished || state.stage === STAGES.length - 1 ? { stage: 0, finished: false, playing: true } : { playing: true }),
    pause: () => { store.set({ playing: false }); sched.stop("simtype"); setText(simAscii, STAGES[state.stage].ascii); },
    replay: () => {
      const was = state.stage;
      store.set({ stage: 0, finished: false, playing: false });
      if (was === 0) { renderStage(state); if (state.follow) termLoad(); }
      if (!reduced) store.set({ playing: true });
    },
    prev: () => store.set({ stage: Math.max(0, state.stage - 1), playing: false, finished: false }),
    next: () => { const n = Math.min(STAGES.length - 1, state.stage + 1); store.set({ stage: n, playing: false, finished: n === STAGES.length - 1 }); },
    jump: (b) => { const n = Number(b.dataset.stage); store.set({ stage: n, playing: false, finished: n === STAGES.length - 1 }); },
    "intro-replay": playIntro,
    flow: (b) => store.set({ flow: b.dataset.flow }),
    why: (b) => store.set({ why: b.dataset.why }),
    route: (b) => { if (state.tag === b.dataset.tag) renderRoute(); else store.set({ tag: b.dataset.tag }); },
    feature: (b) => { const i = Number(b.dataset.feature); store.set({ feature: i, demo: 0, highlight: FEATURES[i].roles }); },
    "feat-demo": () => store.set({ demo: state.demo + 1 }),
    "term-replay": () => termLoad(true),
    "term-pause": () => store.set({ termPaused: !state.termPaused }),
    "term-step": termStepWhole,
    "term-follow": () => store.set({ follow: !state.follow }),
    "panel-close": () => store.set({ selectedAgent: null }),
    show: (b) => {
      const d = b.dataset, patch = { playing: false };
      if (d.stage) { patch.stage = Number(d.stage); patch.finished = patch.stage === STAGES.length - 1; }
      if (d.flow) patch.flow = d.flow;
      if (d.agent) patch.focus = d.agent;
      store.set(patch);
      const sec = $(d.target);
      sec.scrollIntoView({ behavior: smooth(), block: "start" });
      let focus = null;
      if (d.target === "simulation") focus = jumps.querySelector('[aria-current="step"]');
      else if (d.target === "architecture") focus = arch.querySelector('[data-agent="' + d.agent + '"]');
      else focus = sec.querySelector('[data-act="route"]');
      if (focus) focus.focus({ preventScroll: true });
    }
  };
  document.addEventListener("click", (e) => {
    const act = e.target.closest("[data-act]");
    if (act && ACTIONS[act.dataset.act]) { ACTIONS[act.dataset.act](act); return; }
    const ag = e.target.closest("[data-agent]");
    if (ag) selectAgent(ag.dataset.agent, ag);
  });

  /* ---------- Lifecycle: visibility, tab state, reduced motion ---------- */

  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((en) => { visible[en.target.id] = en.isIntersecting; });
      syncAll();
    }, { rootMargin: "80px 0px" });
    document.querySelectorAll("main > section").forEach((s) => io.observe(s));
  } else {
    document.querySelectorAll("main > section").forEach((s) => { visible[s.id] = true; });
  }
  document.addEventListener("visibilitychange", syncAll);
  function applyMotion() {
    document.documentElement.classList.toggle("reduced", reduced);
    $("intro-replay").hidden = reduced;
    $("term-pause").hidden = reduced;
    if (reduced) {
      if (state.playing) store.set({ playing: false });
      introStep = INTRO_END; renderIntro(introStep); sched.stop("intro");
      startSimType();
      whyK = state.why === "with" ? 5 : 0; setText(whyText, whyArt(whyK)); sched.stop("why");
      if (state.tag) { routeLit = 4; paintRoute(); sched.stop("route"); }
      termLoad();
    } else {
      termMeter();
    }
    syncAll();
  }
  mq.addEventListener("change", (e) => { reduced = e.matches; applyMotion(); });

  /* ---------- Initial render ---------- */

  renderArchFlow();
  setText(whyText, whyArt(0));
  renderWhy();
  store.set({ feature: 0, highlight: FEATURES[0].roles });
  renderFeature();
  renderStage(state, true);
  renderControls(state);
  termLoad();
  applyMotion();
  playIntro();
})();
