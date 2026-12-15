"""think/exec redesign phase 6: the /councilflow chain (think -> exec -> read on one session, always the execute path).

The Lead assumes the Planner's defaults (`lead-assumed`); cf refuses a lead-assumed approval until every risky default
(one touching a core or guarded item) has been accepted by the Owner, so the chain stops at most once, before exec.
"""
import json
from pathlib import Path

from helpers import CRITERIA, FIXED, RepoCase
from test_spec import spec_md
from test_think_session import converge, item, think

SAFE = {"text": "the spec lives in docs/specs/", "items": []}
RISKY = {"text": "add only handles numbers; strings stay out", "items": ["I1"], "outcome": True}
CONTEXT = {"text": "commands use python on PATH", "items": ["I1"]}  # names a core item, changes no outcome


class ChainTests(RepoCase):
    def rec(self, kind, obj, code=0):
        c, out = self.cf("think", "record", self.s, "--kind", kind, "--from", self.jfile(f"{kind}.json", obj))
        self.assertEqual(c, code, out)
        return out

    def planner(self, obj):
        box = self.sd / "outbox" / f"think-{obj['round']}.json"
        box.parent.mkdir(exist_ok=True)
        box.write_text(json.dumps(obj), encoding="utf-8")
        return self.ok("think", "record", self.s)

    def owner_inputs(self) -> list[dict]:
        """Every event that needed the Owner after their opening words."""
        ev = [json.loads(l) for l in (self.sd / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        return [e for e in ev[1:] if e["kind"] == "owner" or e.get("by") == "owner"]

    def think_until_draft(self, defaults):
        out = self.ok("think", "start", "--owner-from", self.jfile("o.txt", "fix add in calc"))
        self.s, self.sd = out["session"], Path(out["dir"])
        self.rec("autonomy", {"level": 1, "line": "Autonomy: level 1 (one Planner round)"})  # chosen, not asked
        self.ok("think", "dispatch", self.s)
        held = self.planner(think(1, [item("I1", text="add returns the sum"),
                                      item("I2", "optional", "creative", text="a docstring")]))["held"]
        self.rec("accept", {"proposal": "E3", "items": held, "by": "lead-assumed"})  # the Owner's own ask, as read
        self.assertIn("--converge", self.ok("think", "status", self.s)["next_action"])
        self.ok("think", "dispatch", self.s, "--converge")
        self.planner(converge(2, spec_draft=spec_md(), defaults=defaults))

    def execute_and_read(self):
        dfl = self.ok("think", "status", self.s)["open_defaults"]
        if dfl["other"]:
            self.rec("accept", {"defaults": [x["id"] for x in dfl["other"]], "by": "lead-assumed"})
        self.rec("approval", {"choice": "execute", "workdir": ".", "by": "lead-assumed"})
        self.ok("think", "dispatch", self.s, "--final")
        self.planner({"schema": "cf3-think-1", "round": 3, "mode": "final", "spec": spec_md(), "issues": [],
                      "findings": []})
        spec = f"docs/specs/{self.s}.md"
        self.ok("think", "save", self.s, "--to", spec)
        self.d = Path(self.ok("start", "--spec", spec)["run"])  # same commit: not stale, no question
        self.to_dispatch(planner="used")
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")
        out = self.ok("review", "start", spec, "--run", self.d.name)  # /cf:read on the same spec and run
        disp = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))
        v = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": disp["nonce"], "outcome": "PASS",
             "criteria": [{"id": c["id"], "result": "pass", "basis": "ran it"} for c in CRITERIA],
             "command_meaningfulness": [], "judgments": [], "issues": [], "findings": []}
        self.assertEqual(self.ok("review", "verdict", out["review"], "--from", self.jfile("rv.json", v))["verdict"], "PASS")
        return self.ok("think", "status", self.s)

    def test_no_risky_defaults_needs_no_owner_input_until_the_report(self):
        self.think_until_draft([SAFE, CONTEXT])
        st = self.execute_and_read()
        self.assertEqual(self.owner_inputs(), [])
        # the report lists every assumption
        what = [(a["what"], a.get("id") or a.get("choice") or a.get("proposal")) for a in st["assumed"]]
        self.assertEqual(what, [("accepted", "E3"), ("default", "D1"), ("default", "D2"), ("approval", "execute")])
        self.assertEqual(st["assumed"][1]["text"], SAFE["text"])

    def test_one_core_default_stops_exactly_once_before_exec(self):
        self.think_until_draft([SAFE, RISKY])
        st = self.ok("think", "status", self.s)
        self.assertEqual([x["id"] for x in st["open_defaults"]["risky"]], ["D2"])
        # the Lead cannot assume it, and cannot take the execute path around it
        self.rec("accept", {"defaults": ["D1", "D2"], "by": "lead-assumed"}, code=1)
        self.rec("accept", {"defaults": ["D1"], "by": "lead-assumed"})
        out = self.rec("approval", {"choice": "execute", "workdir": ".", "by": "lead-assumed"}, code=1)
        self.assertIn("D2", out["error"])
        self.assertFalse((self.repo / ".councilflow/lib/runs").exists())  # nothing executed yet
        # the one stop: the Lead puts the risky default to the Owner, who accepts it
        self.rec("accept", {"defaults": ["D2"], "by": "owner"})
        self.assertEqual(self.ok("think", "status", self.s)["open_defaults"], {"risky": [], "other": []})
        st = self.execute_and_read()
        stops = self.owner_inputs()
        self.assertEqual([(e["kind"], e.get("defaults")) for e in stops], [("accept", ["D2"])])
        ev = [json.loads(l) for l in (self.sd / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        approval = next(e["seq"] for e in ev if e["kind"] == "approval")
        self.assertLess(stops[0]["seq"], approval)  # before exec
        self.assertEqual([a.get("id") for a in st["assumed"] if a["what"] == "default"], ["D1"])

    def test_what_the_lead_may_not_assume(self):
        out = self.ok("think", "start", "--owner-from", self.jfile("o.txt", "fix add, and protect the import check"))
        self.s, self.sd = out["session"], Path(out["dir"])
        self.rec("autonomy", {"level": 2})
        self.planner(think(1, [item("I1"), item("I2", cls="guarded", text="keep the import check")]))
        self.assertIn("I2: only the Owner", self.rec("accept", {"proposal": "E3", "by": "lead-assumed"}, code=1)["error"])
        self.rec("accept", {"proposal": "E3", "items": ["I1"], "by": "lead-assumed"})
        self.rec("accept", {"proposal": "E3", "items": ["I2"], "by": "owner"})
        self.planner(think(2, [item("I1", text="add returns the sum of any two numbers")]))
        self.rec("accept", {"proposal": "E6", "by": "lead-assumed"}, code=1)  # rewriting a core item: Owner only
        self.rec("approval", {"choice": "save", "workdir": ".", "by": "lead-assumed"}, code=1)
        self.rec("approval", {"choice": "notes", "by": "lead-assumed"}, code=1)


class LeadTemplateTests(__import__("unittest").TestCase):
    def test_lead_runs_the_chain(self):
        t = (Path(__file__).resolve().parents[1] / "councilflow" / "templates" / "lead.SKILL.md").read_text(encoding="utf-8")
        for want in ("one think session", "always on the execute path", "cf think start --owner-from -",
                     '"by": "lead-assumed"', "open_defaults", "**The one stop (only if needed).**", "**one** message",
                     '{"choice": "execute"', "cf think dispatch <session> --final", "cf start --spec",
                     "cf review start <spec path> --run <run>", "**every assumption you made**", "`assumed`"):
            self.assertIn(want, t)
        for gone in ("enhanced prompt", "Agree the acceptance criteria", "cf start --task"):
            self.assertNotIn(gone, t)
