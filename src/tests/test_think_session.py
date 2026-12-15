"""Think sessions (think/exec redesign phase 1): the append-only event log, the item ledger and the snapshot."""
import json
from pathlib import Path
import unittest

from helpers import RepoCase

TPL = Path(__file__).resolve().parents[1] / "councilflow" / "templates"
GUARDED = [  # the guarded rule, kept word for word through the role swap
    "| `guarded` | Does it change a gate, permission, verification step, data deletion or deployment? | Improve how; "
    "never weaken the protection. |",
    "An `added` item may never be `guarded`. Only the Owner raises a change to a protection; if you think one is "
    "needed, put it under Uncertain.",
    "A `guarded` item must not weaken a protection (gates, permissions, verification, deletion, deployment). If it "
    "would, say so instead of planning it.",
]

OWNER = "  build a website for councilflow —\n\twith the council graph, ñ  \n"


def item(iid, tag="core", cls="build", text=None, **kw):
    return {"id": iid, "tag": tag, "class": cls, "text": text or f"item {iid}", **kw}


def added(iid, **kw):
    return item(iid, "added", "creative", trace="serves 'show what you get'", absence="the idea is hard to see", **kw)


def think(rnd=1, items=(), **kw):
    kw.setdefault("sections", {})
    kw["sections"].setdefault("missed", "nothing found")
    return {"schema": "cf3-think-1", "round": rnd, "items": list(items), "issues": [], "findings": [], **kw}


class ThinkSessionTests(RepoCase):
    def setUp(self):
        super().setUp()
        src = self.tmp / "owner.txt"
        src.write_bytes(OWNER.encode("utf-8"))
        out = self.ok("think", "start", "--owner-from", str(src))
        self.s, self.d = out["session"], Path(out["dir"])
        self.assertEqual(out["recorded"], "E1")

    # ---- helpers ----
    def planner(self, obj, rnd=None) -> tuple[int, dict]:
        """The Planner writes to the outbox and replies "saved <path>"; the Lead records without --from."""
        rnd = rnd or obj.get("round", 1)
        p = self.d / "outbox" / f"think-{rnd}.json"
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(obj), encoding="utf-8")
        return self.cf("think", "record", self.s)

    def lead(self, kind, payload) -> tuple[int, dict]:
        return self.cf("think", "record", self.s, "--kind", kind, "--from", self.jfile(f"{kind}.json", payload))

    def status(self) -> dict:
        return self.ok("think", "status", self.s)

    def events(self) -> list[dict]:
        return [json.loads(x) for x in (self.d / "events.jsonl").read_text(encoding="utf-8").splitlines()]

    # ---- the log ----
    def test_owner_words_are_stored_verbatim(self):
        self.assertEqual(self.events()[0]["text"], OWNER)
        self.assertEqual(self.events()[0]["kind"], "owner")

    def test_edits_other_than_an_append_are_refused(self):
        self.assertEqual(self.lead("autonomy", {"level": 2, "line": "level 2: two Planner rounds"})[0], 0)
        self.assertEqual(self.lead("decision", {"text": "static site only"})[0], 0)
        p = self.d / "events.jsonl"
        good = p.read_bytes()
        lines = good.split(b"\n")[:-1]

        def tampered(data: bytes, what: str):
            p.write_bytes(data)
            for verb in ("status", "snapshot"):
                code, out = self.cf("think", verb, self.s)
                self.assertEqual(code, 1, (what, out))
                self.assertTrue(out.get("tampered"), (what, out))
            code, out = self.lead("decision", {"text": "more"})
            self.assertTrue(out.get("tampered"), (what, out))
            p.write_bytes(good)

        tampered(good.replace(b"static site only", b"dynamic site ok"), "edit last")
        tampered(good.replace(b"councilflow", b"councilfl0w", 1), "edit first")
        tampered(b"\n".join(lines[:-1]) + b"\n", "truncate")
        tampered(b"\n".join([lines[0], lines[2], lines[1]]) + b"\n", "reorder")
        tampered(b"", "emptied")
        # an event appended by hand that cf would refuse (accept of nothing) is not taken as a record
        forged = {"seq": 4, "kind": "accept", "proposal": "E9", "by": "owner", "at": "x",
                  "prev": __import__("hashlib").sha256(lines[-1]).hexdigest()}
        tampered(good + json.dumps(forged).encode() + b"\n", "forged append")
        self.assertEqual(self.status()["events"], 3)  # restored: still readable
        self.assertEqual(self.lead("decision", {"text": "more"})[0], 0)  # and cf appends fine

    def test_a_torn_trailing_line_is_a_crashed_append_not_a_record(self):
        p = self.d / "events.jsonl"
        p.write_bytes(p.read_bytes() + b'{"seq": 2, "kind": "dec')
        self.assertEqual(self.status()["events"], 1)
        self.assertEqual(self.lead("decision", {"text": "after a crash"})[0], 0)
        self.assertEqual([e["kind"] for e in self.events()], ["owner", "decision"])

    # ---- the item ledger ----
    def test_a_core_proposal_changes_nothing_until_accepted(self):
        code, out = self.planner(think(1, [item("I1", text="a landing page"), added("I2"),
                                           item("I3", "optional", "creative", text="dark mode")]))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["held"], ["I1"])
        st = self.status()
        self.assertEqual(st["pending"], {"I1": "E2"})
        self.assertEqual(st["items"], {"in": ["I2"], "optional": ["I3"]})  # I1 is not in the ledger yet
        self.assertFalse((self.d / "outbox" / "think-1.json").exists())  # the outbox is consumed
        self.assertIn("accept", st["next_action"])

        self.assertEqual(self.lead("accept", {"proposal": "E2"})[0], 0)
        st = self.status()
        self.assertEqual((st["pending"], st["items"]["in"]), ({}, ["I1", "I2"]))

        # round 2 rewrites the core item and tries to drop it in a later round: both held
        code, out = self.planner(think(2, [item("I1", text="a landing page"), item("I4", text="docs page")]))
        self.assertEqual(out["held"], ["I4"])  # I1 restated unchanged: nothing held
        self.lead("reject", {"proposal": "E4"})
        code, out = self.planner(think(3, [item("I1", text="a whole web app")], drop=["I2"]))
        self.assertEqual(out["held"], ["I1"])
        st = self.status()
        self.assertEqual(st["items"].get("dropped"), ["I2"])  # an added item is the Planner's to drop
        snap = (self.d / "snapshot.md")
        self.ok("think", "snapshot", self.s)
        text = snap.read_text(encoding="utf-8")
        self.assertIn("I1 [core · build] in — a landing page", text)  # the ledger keeps the accepted text
        self.assertIn("E6 → I1 change: [core · build] a whole web app", text)
        self.assertIn("E4 → I4 new: docs page (E5)", text)  # rejected, kept so it is not re-proposed

        # demoting a core item to optional is a core change too
        self.lead("reject", {"proposal": "E6"})
        code, out = self.planner(think(4, [item("I1", "optional", "creative", text="a landing page")]))
        self.assertEqual(out["held"], ["I1"])
        self.assertEqual(self.status()["items"]["in"], ["I1"])

    def test_accept_must_name_a_pending_proposal_and_optional_items_need_approval(self):
        self.planner(think(1, [item("I1"), item("I2", "optional", "creative")]))
        self.assertIn("no pending core change", self.lead("accept", {"proposal": "E1"})[1]["error"])
        self.assertIn("not pending", self.lead("accept", {"proposal": "E2", "items": ["I9"]})[1]["error"])
        self.assertIn("not an optional item", self.lead("accept", {"items": ["I1"]})[1]["error"])
        self.assertEqual(self.lead("accept", {"items": ["I2"]})[0], 0)
        self.assertEqual(self.status()["items"]["approved"], ["I2"])

    def test_planner_output_rules(self):
        cases = [
            (think(1, [item("I1", "added", "creative")]), "trace"),
            (think(1, [added("I1", **{"class": "guarded"})]), "never be guarded"),
            (think(1, [added(f"I{n}") for n in range(1, 5)]), "at most 3 added"),
            (think(2, [item("I1")]), "round 2, the session is on round 1"),  # a stale reply
            ({"schema": "cf3-think-1", "round": 1, "items": [], "sections": {"missed": ""}},
             "`issues` and `findings` are required"),
            ({"schema": "cf3-think-1", "round": 1, "items": [], "issues": [], "findings": []}, "with `missed`"),
            (think(1, sections={"questions": [{"q": "q", "default": "d"}] * 6}), "at most 5 questions"),
            (think(1, [item("X1")]), "item id"),
        ]
        for obj, msg in cases:
            code, out = self.planner(obj, rnd=1)
            self.assertEqual(code, 1, (msg, out))
            self.assertIn(msg, out["error"])
        self.assertEqual(len(list((self.d / "rejected").glob("think-1-*.json"))), 8)  # evidence kept
        self.assertEqual(self.status()["rounds"], 0)
        self.assertEqual(self.planner(think(1, [added("I1")]))[0], 0)

    def test_lead_event_kinds(self):
        for kind, payload in [("autonomy", {"level": 4}), ("budget_extend", {"by": 1, "reason": "Owner asked"}),
                              ("decision", {"text": "no backend", "constraint": True}),
                              ("approval", {"choice": "save"}), ("gap", {"text": "no favicon in the spec", "tier": 3})]:
            self.assertEqual(self.lead(kind, payload)[0], 0, kind)
        st = self.status()
        self.assertEqual((st["autonomy"], st["budget"], st["approval"]), (4, 6, "save"))
        self.assertIn("level must be", self.lead("autonomy", {"level": 7})[1]["error"])
        self.assertIn("--from is required", self.cf("think", "record", self.s, "--kind", "decision")[1]["error"])
        code, out = self.cf("think", "record", self.s, "--kind", "nope", "--from", "-")
        self.assertEqual(code, 1)

    # ---- snapshot ----
    def test_snapshot_keeps_provenance_and_status_within_budget(self):
        self.lead("autonomy", {"level": 2})
        self.lead("decision", {"text": "keep it static", "constraint": True})
        self.planner(think(1, [item("I1", text="landing page"), added("I2", text="council graph"),
                               item("I3", "optional", "creative", text="dark mode")],
                           constraints=[{"text": "no new dependencies", "source": ".claude/CLAUDE.md"}],
                           sections={"plan": "one page", "missed": "", "risks": ["scope creep"], "uncertain": ["deploy target"],
                                     "questions": [{"q": "logo?", "default": "text logo"}]}))
        self.lead("accept", {"proposal": "E4", "by": "lead-assumed"})
        out = self.ok("think", "snapshot", self.s)
        self.assertLess(out["tokens"], 1500)
        self.assertNotIn("warning", out)
        self.assertTrue(out["next_action"].startswith("dispatch a fresh Planner"), out["next_action"])
        text = Path(out["snapshot"]).read_text(encoding="utf-8")
        for want in ["autonomy level 2 (budget 2)", "E1: ", "E3 (owner): keep it static",
                     "I1 [core · build] in — landing page (E4; E4 accepted E5 (lead-assumed))",
                     "I2 [added · creative] in — council graph Trace: serves 'show what you get' Absence: the idea "
                     "is hard to see (E4; E4 proposed)", "I3 [optional · creative] optional — dark mode",
                     "C1 keep it static (source: owner; E3)", "C2 no new dependencies (source: .claude/CLAUDE.md; E4)",
                     "## Planner (from E4, round 1)", "### What the prompt missed\nnothing found",
                     "### Uncertain (for the Owner)\n- deploy target",
                     "- logo? (default: text logo)"]:
            self.assertIn(want, text)

    def test_snapshot_soft_warning_and_hard_refusal(self):
        long = "word " * 1300  # ~1625 tokens of plan
        self.planner(think(1, [item("I1", "optional", "creative")], sections={"plan": long}))
        out = self.ok("think", "snapshot", self.s)
        self.assertIn("soft limit", out["warning"])
        self.assertTrue(Path(out["snapshot"]).is_file())
        self.planner(think(2, [item("I1", "optional", "creative")], sections={"plan": long * 2}))
        out = self.refused("think", "snapshot", self.s, contains="over the hard limit of 2500")
        self.assertIn("planner", out["error"])  # reports which section is big
        self.assertFalse((self.d / "snapshot.md").exists())  # no stale snapshot left for the Planner

    def test_long_owner_words_are_quoted_not_copied(self):
        src = self.tmp / "long.txt"
        src.write_text("x" * 5000, encoding="utf-8")
        self.ok("think", "record", self.s, "--kind", "owner", "--from", str(src))
        out = self.ok("think", "snapshot", self.s)
        self.assertLess(out["tokens"], 1500)
        self.assertEqual(self.events()[-1]["text"], "x" * 5000)

    def test_think_save_still_works_and_needs_its_flags(self):
        self.refused("think", "save", "--from", "x.md", contains="--to")
        self.refused("think", "save", "--from", "x.md", "--to", "d.md", "--kind", "owner", contains="notes or spec")


class RoleSwapTemplateTests(unittest.TestCase):
    def setUp(self):
        self.think = (TPL / "think.SKILL.md").read_text(encoding="utf-8")
        self.planner = (TPL / "planner.md").read_text(encoding="utf-8")

    def test_guarded_rule_kept_word_for_word(self):
        for rule in GUARDED:
            self.assertIn(rule, self.planner)

    def test_lead_no_longer_engineers_the_idea(self):
        for gone in ("Enhanced prompt", "enhanced prompt", "Approval gate", "go, or tweak?", "What would make this "
                     "exceptional", "passes **all four** tests", "[core|added|optional]"):
            self.assertNotIn(gone, self.think)
        for want in ("cf think start --owner-from -", "--kind autonomy", "cf think snapshot", "cf think record",
                     "never write items", "--kind accept", "budget_extend"):
            self.assertIn(want, self.think)

    def test_planner_owns_items_and_explores_by_level(self):
        self.assertNotIn("do not run a separate brainstorm", self.planner)
        for want in ("you own the items", "Explore only `creative` items", "passes **all four** tests",
                     "At most **3** `added` items", "cf3-think-1", "saved <path>", "snapshot path"):
            self.assertIn(want, self.planner)
