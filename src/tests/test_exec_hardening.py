"""think/exec redesign phase 5: stale specs, the Worker's spec-gap tiers, and /cf:read checking tier-1 judgment calls."""
import json
from pathlib import Path

from helpers import CRITERIA, FIXED, RepoCase
from test_spec import spec_md
from test_think_session import converge, item, think


class ExecHardeningTests(RepoCase):
    # ---- fixtures ----
    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def move_head(self, name="notes.txt"):
        self.write(name, "moved\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "move")

    def think_spec(self, to="docs/specs/fix.md") -> str:
        """A spec made the phase-4 way: a think session, its approval and final output, saved with cf think save."""
        out = self.ok("think", "start", "--owner-from", self.jfile("o.txt", "fix add in calc"))
        s = self.s = out["session"]
        rec = lambda kind, obj: self.ok("think", "record", s, "--kind", kind, "--from", self.jfile(f"{kind}.json", obj))
        box = lambda obj: (Path(out["dir"]) / "outbox").mkdir(exist_ok=True) or \
            (Path(out["dir"]) / "outbox" / f"think-{obj['round']}.json").write_text(json.dumps(obj), encoding="utf-8")
        rec("autonomy", {"level": 1})
        box(think(1, [item("I1", text="fix add in calc")]))
        self.ok("think", "record", s)
        rec("accept", {"proposal": "E3"})
        box(converge(2, spec_draft=spec_md()))
        self.ok("think", "record", s)
        rec("approval", {"choice": "execute", "workdir": "."})
        box({"schema": "cf3-think-1", "round": 3, "mode": "final", "spec": spec_md(), "issues": [], "findings": []})
        self.ok("think", "record", s)
        self.ok("think", "save", s, "--to", to)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "spec")  # the spec is committed; HEAD moved past its base_commit
        return to

    def plain_spec(self, to="docs/specs/fix.md", **extra) -> str:
        self.write(to, spec_md(**extra))
        return to

    def start_spec(self, path, *flags) -> Path:
        out = self.ok("start", "--spec", path, *flags)
        self.d = Path(out["run"])
        return self.d

    def report_file(self, n=1, **kw):
        return self.jfile(f"r{n}.json", self.report_obj(n, **kw))

    # ---- staleness ----
    def test_stale_spec_asks_run_anyway_or_reopen(self):
        path = self.plain_spec(base_commit=self.head())
        self.move_head("calc_notes.txt")
        code, out = self.cf("start", "--spec", path)
        self.assertEqual(code, 1, out)
        self.assertIn("Run anyway, or reopen /cf:think?", out["next_action"])
        self.assertEqual(out["stale_spec"]["head"], self.head())
        self.assertEqual(out["stale_spec"]["writes_changed"], [])
        self.assertFalse((self.repo / ".councilflow/lib/runs").exists())  # no run until the Owner answers

        d = self.start_spec(path, "--stale", "run-anyway")
        st = self.run_json()["spec_stale"]
        self.assertEqual((st["decision"], st["head"]), ("run_anyway", self.head()))
        self.assertIn("the Owner chose run anyway", "".join(
            json.loads(l).get("event", "") for l in (d / "ledger.jsonl").read_text(encoding="utf-8").splitlines()))

    def test_stale_spec_names_changed_writes_and_fresh_specs_need_no_answer(self):
        base = self.head()
        self.write("calc.py", "def add(a, b):\n    return a - b  # touched\n")
        self.git("commit", "-qam", "touch calc")
        out = self.refused("start", "--spec", self.plain_spec(base_commit=base), contains="ask the Owner")
        self.assertEqual(out["stale_spec"]["writes_changed"], ["calc.py"])
        fresh = self.plain_spec("docs/specs/fresh.md", base_commit=self.head())
        self.refused("start", "--spec", fresh, "--stale", "run-anyway", contains="not stale")
        self.refused("start", "--spec", self.plain_spec("docs/specs/old.md"), "--stale", "reopen",
                     contains="only to a spec that records its base_commit")
        self.start_spec(fresh)
        self.assertNotIn("spec_stale", self.run_json())

    def test_reopen_logs_a_decision_in_the_think_session(self):
        path = self.think_spec()
        out = self.refused("start", "--spec", path, contains="reopen /cf:think")
        self.assertEqual(out["stale_spec"]["think_session"], self.s)
        out = self.ok("start", "--spec", path, "--stale", "reopen")
        self.assertEqual(out["reopened"], self.s)
        self.assertFalse((self.repo / ".councilflow/lib/runs").exists())
        st = self.ok("think", "status", self.s)
        self.assertIsNone(st["spec_draft"])  # the decision outdated the draft and the approval
        self.assertIn("--converge", st["next_action"])
        ev = (self.repo / ".councilflow/think" / self.s / "events.jsonl").read_text(encoding="utf-8").splitlines()
        last = json.loads(ev[-1])
        self.assertEqual((last["kind"], last["by"]), ("decision", "owner"))
        self.assertIn("reopened from /cf:exec", last["text"])

    # ---- spec gaps ----
    def test_tier2_gap_pauses_instead_of_improvising(self):
        self.start_spec(self.plain_spec())
        self.packet(planner="used")
        gap = {"kind": "spec_gap", "tier": 2, "detail": "the spec does not say whether add must accept strings"}
        code, out = self.cf("save-json", self.d, "--kind", "report", "--from",
                            self.report_file(changed=[], blocker=gap, summary="stopped: spec gap"))
        self.assertEqual(code, 3, out)
        run = self.run_json()
        self.assertEqual((run["status"], run["pause"]["cause"], run["pause"]["tier"]), ("PAUSED", "spec_gap", 2))
        self.assertIn("--answer", out["next_action"])
        self.assertEqual(run["pause"]["options"], ["retry", "abort"])

        self.refused("resume", self.d, contains="needs the Owner's answer")
        self.refused("resume", self.d, "--decision", "skip", "--answer", "x", contains="retry")
        out = self.ok("resume", self.d, "--answer", "numbers only; strings may raise TypeError")
        run = self.run_json()
        self.assertEqual((run["attempt"], run["max_attempts"], run["attempts"][-1]["result"]), (2, 4, "spec_gap"))
        self.packet(2, planner="used")
        pkt = json.loads((self.d / "lead/PACKET-2.json").read_text(encoding="utf-8"))
        self.assertEqual(pkt["spec_answers"][0]["answer"], "numbers only; strings may raise TypeError")
        self.assertIn("accept strings", pkt["spec_answers"][0]["gap"])

    def test_gap_rules_and_tier1_judgment_issues(self):
        self.start_spec(self.plain_spec())
        self.packet(planner="used")
        self.refused("save-json", self.d, "--kind", "report", "--from",
                     self.report_file(blocker={"kind": "spec_gap", "detail": "x"}), contains="needs tier 2")
        self.write("calc.py", FIXED)
        call = {"what": "kept add's signature (a, b)", "why": "the spec is silent on keyword arguments",
                "kind": "judgment", "instead": "positional only, as before"}
        self.ok("save-json", self.d, "--kind", "report", "--from", self.report_file(issues=[call]))
        self.assertEqual(self.run_json()["state"], "CHECK")
        self.refused("resume", self.d, "--answer", "x", contains="only a PAUSED run")

    def test_tier3_gap_records_a_gap_in_the_think_session(self):
        path = self.think_spec()
        self.start_spec(path, "--stale", "run-anyway")
        self.packet(planner="used")
        gap = {"kind": "spec_gap", "tier": 3, "detail": "add must also handle money; that changes the core item"}
        code, out = self.cf("save-json", self.d, "--kind", "report", "--from",
                            self.report_file(changed=[], blocker=gap, summary="stopped"))
        self.assertEqual(code, 3, out)
        p = self.run_json()["pause"]
        self.assertEqual((p["tier"], p["think_gap"]["session"]), (3, self.s))
        self.assertIn("reopen /cf:think", p["offer"])
        ev = json.loads((self.repo / ".councilflow/think" / self.s / "events.jsonl").read_text(
            encoding="utf-8").splitlines()[-1])
        self.assertEqual((ev["kind"], ev["tier"], ev["text"]), ("gap", 3, gap["detail"]))
        self.assertTrue(ev["source"].startswith(self.d.name))
        self.assertIn("--converge", self.ok("think", "status", self.s)["next_action"])  # think reopens on it
        self.assertEqual(self.ok("resume", self.d, "--decision", "abort")["status"], "ABANDONED")

    # ---- /cf:read checks tier-1 judgment calls ----
    def review_verdict(self, review, judgments=None, outcome="PASS"):
        disp = json.loads((Path(review) / "REVIEW.json").read_text(encoding="utf-8"))
        v = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": disp["nonce"], "outcome": outcome,
             "criteria": [{"id": c["id"], "result": "pass", "basis": "ran it"} for c in CRITERIA],
             "command_meaningfulness": [], "issues": [], "findings": []}
        if judgments is not None:
            v["judgments"] = judgments
        return self.cf("review", "verdict", review, "--from", self.jfile("v.json", v))

    def test_read_checks_tier1_judgment_calls_against_the_spec(self):
        path = self.plain_spec()
        self.start_spec(path)
        self.packet(planner="used")
        self.write("calc.py", FIXED)
        call = {"what": "kept add positional-only", "why": "spec silent on kwargs", "kind": "judgment",
                "instead": "positional only"}
        self.ok("save-json", self.d, "--kind", "report", "--from", self.report_file(issues=[call]))
        out = self.ok("review", "start", path)
        self.assertEqual((out["run"], out["judgment_calls"]), (self.d.name, ["J1"]))
        self.assertIn("tier-1 judgment calls", out["next_action"])
        disp = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))
        self.assertEqual(disp["judgment_calls"][0]["chose"], "positional only")

        code, res = self.review_verdict(out["review"])
        self.assertIn("judge exactly the tier-1 judgment calls (J1)", res["error"])
        code, res = self.review_verdict(out["review"], [{"id": "J1", "result": "conflicts", "basis": "spec says kwargs"}])
        self.assertIn("cannot stand on judgment calls that conflict", res["error"])
        code, res = self.review_verdict(out["review"], [{"id": "J1", "result": "conflicts", "basis": "spec says kwargs"}],
                                        "FAIL")
        self.assertEqual((code, res["judgment_conflicts"]), (0, ["J1"]))

        out = self.ok("review", "start", path, "--run", self.d.name)
        code, res = self.review_verdict(out["review"], [{"id": "J1", "result": "consistent", "basis": "spec allows it"}])
        self.assertEqual((code, res["verdict"]), (0, "PASS"))
        other = self.plain_spec("docs/specs/other.md", writes=("calc.py", "x.py"))
        self.refused("review", "start", other, "--run", self.d.name, contains="did not execute this spec")
        self.assertEqual(self.ok("review", "start", other)["judgment_calls"], [])


class Phase5TemplateTests(__import__("unittest").TestCase):
    def test_prompts(self):
        tpl = Path(__file__).resolve().parents[1] / "councilflow" / "templates"
        read = lambda n: (tpl / n).read_text(encoding="utf-8")
        w = read("worker.md")
        for want in ("gap test", "**all five**", '"kind": "judgment"', '"kind": "spec_gap", "tier": 2',
                     '"kind": "spec_gap", "tier": 3', "spec_answers", "Never improvise"):
            self.assertIn(want, w)
        e = read("exec.SKILL.md")
        for want in ("Run anyway, or reopen /cf:think?", "--stale run-anyway", "--stale reopen", "cause `spec_gap`",
                     '--decision retry --answer'):
            self.assertIn(want, e)
        r = read("read.SKILL.md")
        for want in ("judgment_calls", '"judgments"', "A PASS cannot stand on a conflict"):
            self.assertIn(want, r)
