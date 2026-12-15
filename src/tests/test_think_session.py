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


class SessionCase(RepoCase):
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

    def level(self, n):
        self.assertEqual(self.lead("autonomy", {"level": n})[0], 0)

    def status(self) -> dict:
        return self.ok("think", "status", self.s)

    def events(self) -> list[dict]:
        return [json.loads(x) for x in (self.d / "events.jsonl").read_text(encoding="utf-8").splitlines()]


class ThinkSessionTests(SessionCase):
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
        self.level(4)
        code, out = self.planner(think(1, [item("I1", text="a landing page"), added("I2"),
                                           item("I3", "optional", "creative", text="dark mode")]))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["held"], ["I1"])
        st = self.status()
        self.assertEqual(st["pending"], {"I1": "E3"})
        self.assertEqual(st["items"], {"in": ["I2"], "optional": ["I3"]})  # I1 is not in the ledger yet
        self.assertFalse((self.d / "outbox" / "think-1.json").exists())  # the outbox is consumed
        self.assertIn("accept", st["next_action"])

        self.assertEqual(self.lead("accept", {"proposal": "E3"})[0], 0)
        st = self.status()
        self.assertEqual((st["pending"], st["items"]["in"]), ({}, ["I1", "I2"]))

        # round 2 rewrites the core item and tries to drop it in a later round: both held
        code, out = self.planner(think(2, [item("I1", text="a landing page"), item("I4", text="docs page")]))
        self.assertEqual(out["held"], ["I4"])  # I1 restated unchanged: nothing held
        self.lead("reject", {"proposal": "E5"})
        code, out = self.planner(think(3, [item("I1", text="a whole web app")], drop=["I2"]))
        self.assertEqual(out["held"], ["I1"])
        st = self.status()
        self.assertEqual(st["items"].get("dropped"), ["I2"])  # an added item is the Planner's to drop
        snap = (self.d / "snapshot.md")
        self.ok("think", "snapshot", self.s)
        text = snap.read_text(encoding="utf-8")
        self.assertIn("I1 [core · build] in — a landing page", text)  # the ledger keeps the accepted text
        self.assertIn("E7 → I1 change: [core · build] a whole web app", text)
        self.assertIn("E5 → I4 new: docs page (E6)", text)  # rejected, kept so it is not re-proposed

        # demoting a core item to optional is a core change too
        self.lead("reject", {"proposal": "E7"})
        code, out = self.planner(think(4, [item("I1", "optional", "creative", text="a landing page")]))
        self.assertEqual(out["held"], ["I1"])
        self.assertEqual(self.status()["items"]["in"], ["I1"])

    def test_accept_must_name_a_pending_proposal_and_optional_items_need_approval(self):
        self.level(4)
        self.planner(think(1, [item("I1"), item("I2", "optional", "creative")]))
        self.assertIn("no pending core change", self.lead("accept", {"proposal": "E2"})[1]["error"])
        self.assertIn("not pending", self.lead("accept", {"proposal": "E3", "items": ["I9"]})[1]["error"])
        self.assertIn("not an optional item", self.lead("accept", {"items": ["I1"]})[1]["error"])
        self.assertEqual(self.lead("accept", {"items": ["I2"]})[0], 0)
        self.assertEqual(self.status()["items"]["approved"], ["I2"])

    def test_planner_output_rules(self):
        self.level(4)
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
                              ("approval", {"choice": "notes"}), ("gap", {"text": "no favicon in the spec", "tier": 3})]:
            self.assertEqual(self.lead(kind, payload)[0], 0, kind)
        st = self.status()
        self.assertEqual((st["autonomy"], st["budget"], st["approval"]), (4, {"used": 0, "allowed": 6}, "notes"))
        self.assertIn("level must be", self.lead("autonomy", {"level": 7})[1]["error"])
        self.assertIn("current spec draft", self.lead("approval", {"choice": "save", "workdir": "."})[1]["error"])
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
        self.assertIn("cf think dispatch", out["next_action"])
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
        self.level(4)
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



def converge(rnd, **kw):
    return {"schema": "cf3-think-1", "round": rnd, "mode": "converge", "issues": [], "findings": [], **kw}


class BudgetConvergeTests(SessionCase):
    """Phase 3: Planner rounds are counted against the level budget; at budget cf asks for convergence."""

    def dispatch(self, *flags):
        return self.cf("think", "dispatch", self.s, *flags)

    def test_dispatch_needs_an_autonomy_level(self):
        self.refused("think", "dispatch", self.s, contains="autonomy level first")
        self.assertIn("autonomy", self.status()["next_action"])

    def test_over_budget_dispatch_is_refused_until_budget_extend(self):
        self.level(1)
        code, out = self.dispatch()
        self.assertEqual(code, 0, out)
        self.assertEqual((out["round"], out["mode"], out["budget"]), (1, "explore", {"used": 0, "allowed": 1}))
        self.assertTrue(Path(out["snapshot"]).is_file())
        self.assertTrue(out["outbox"].endswith("outbox/think-1.json"))
        # a refused output is a re-dispatch: it does not count
        self.assertEqual(self.planner(think(1, [item("I1", "added", "creative")]))[0], 1)
        self.assertEqual(self.dispatch()[1]["budget"], {"used": 0, "allowed": 1})
        self.assertEqual(self.planner(think(1, [item("I1", "optional", "creative")]))[0], 0)

        out = self.refused("think", "dispatch", self.s, contains="Planner budget used (1/1)")
        self.assertIn("budget_extend", out["error"])
        self.assertIn("--converge", self.status()["next_action"])
        # the Lead dispatching anyway: the record is refused too
        self.refused("think", "record", self.s, "--kind", "proposal", "--from",
                     self.jfile("r2.json", think(2, [item("I2", "optional", "creative")])), contains="budget used")
        self.assertEqual(self.dispatch("--converge")[0], 0)  # converging is always allowed

        self.assertEqual(self.lead("budget_extend", {"by": 1, "reason": "Owner: one more round"})[0], 0)
        code, out = self.dispatch()
        self.assertEqual((code, out["budget"]), (0, {"used": 1, "allowed": 2}))
        self.assertEqual(self.planner(think(2, [item("I2", "optional", "creative")]))[0], 0)
        self.refused("think", "dispatch", self.s, contains="(2/2)")

    def _one_core_round(self):
        self.level(1)
        self.planner(think(1, [item("I1", text="fix add in calc"), item("I2", "optional", "build", text="docs"),
                               item("I3", cls="guarded", text="keep the import check")]))

    def test_converge_spec_draft_with_defaults(self):
        from test_spec import spec_md
        self._one_core_round()
        self.refused("think", "record", self.s, "--kind", "proposal", "--from",
                     self.jfile("c.json", converge(2, spec_draft=spec_md())), contains="pending core changes (I1, I3)")
        self.lead("accept", {"proposal": "E3"})
        self.assertEqual(self.dispatch("--converge")[1]["mode"], "converge")
        bad = [(converge(2, spec_draft="# no block"), "exactly one"),
               (converge(2, spec_draft=spec_md(), blocker={"why": "x", "items": ["I1"]}), "exactly one of"),
               (converge(2, spec_draft=spec_md(), items=[item("I9")]), "no items here"),
               (converge(2, spec_draft=spec_md(), defaults=[{"text": "x", "items": ["I9"]}]), "not in the ledger")]
        for obj, msg in bad:
            self.assertIn(msg, self.planner(obj)[1]["error"], msg)
        code, out = self.planner(converge(2, spec_draft=spec_md(), defaults=[
            {"text": "workdir is the repository root", "items": []},
            {"text": "fix only add, not the other functions", "items": ["I1"], "outcome": True},
            {"text": "docs left out", "items": ["I2"]},
            {"text": "the import check stays as it is", "items": ["I3"]}]))  # guarded: risky whatever outcome says
        self.assertEqual(code, 0, out)
        self.assertEqual(Path(out["spec_draft"]).read_text(encoding="utf-8"), spec_md())
        self.assertEqual([d["risky"] for d in out["defaults"]], [False, True, False, True])
        st = self.status()
        self.assertEqual((st["converge"]["kind"], st["spec_draft"]), ("spec", out["spec_draft"]))
        self.assertIn("spec draft", st["next_action"])
        snap = Path(self.ok("think", "snapshot", self.s)["snapshot"]).read_text(encoding="utf-8")
        self.assertIn("- D2 (risky): fix only add, not the other functions [I1]", snap)
        # anything that can change the intent outdates the draft: the file goes, cf asks to converge again
        self.ok("think", "record", self.s, "--kind", "decision", "--from", self.jfile("d.json", {"text": "also sub"}))
        self.assertFalse(Path(out["spec_draft"]).exists())
        self.assertIsNone(self.status()["spec_draft"])
        self.assertIn("--converge", self.status()["next_action"])

    def test_a_blocker_produces_no_spec(self):
        from test_spec import spec_md
        self._one_core_round()
        self.lead("accept", {"proposal": "E3"})
        self.planner(converge(2, spec_draft=spec_md()))
        self.assertTrue((self.d / "spec-draft.md").is_file())
        self.ok("think", "record", self.s, "--kind", "owner", "--from", self.jfile("o.txt", "actually, sub too?"))
        self.assertIn("is neither", self.planner(converge(3, blocker={"why": "docs scope", "items": ["I2"]}))[1]["error"])
        code, out = self.planner(converge(3, blocker={"why": "does the Owner want sub fixed too?", "items": ["I1"],
                                                      "questions": [{"q": "fix sub as well?", "default": "no"}]}))
        self.assertEqual(code, 0, out)
        self.assertIsNone(out["spec_draft"])
        self.assertEqual(out["blocker"]["items"], ["I1"])
        self.assertFalse((self.d / "spec-draft.md").exists())  # the earlier draft is gone too
        st = self.status()
        self.assertEqual((st["converge"]["kind"], st["spec_draft"]), ("blocker", None))
        self.assertIn("no spec", st["next_action"])
        snap = Path(self.ok("think", "snapshot", self.s)["snapshot"]).read_text(encoding="utf-8")
        self.assertIn("## Converge: BLOCKER (E7)", snap)
        self.assertIn("- fix sub as well? (default: no)", snap)



class EndOfThinkTests(SessionCase):
    """Phase 4: one save-or-execute question (the approval event), a final spec from the log, notes kept apart."""

    def drafted(self):
        from test_spec import spec_md
        self.level(1)
        self.planner(think(1, [item("I1", text="fix add in calc")]))
        self.lead("accept", {"proposal": "E3"})
        self.planner(converge(2, spec_draft=spec_md(), defaults=[{"text": "workdir .", "items": []}]))

    def final(self, rnd=3, **kw):
        from test_spec import spec_md
        return {"schema": "cf3-think-1", "round": rnd, "mode": "final", "issues": [], "findings": [],
                **(kw or {"spec": spec_md()})}

    def test_save_and_execute_give_byte_identical_specs(self):
        self.drafted()
        texts = []
        for rnd, choice, to in ((3, "save", "docs/specs/a.md"), (4, "execute", "docs/specs/b.md")):
            self.assertEqual(self.lead("approval", {"choice": choice, "workdir": "."})[0], 0)
            out = self.ok("think", "dispatch", self.s, "--final")
            self.assertEqual((out["mode"], out["workdir"], out["approval"]["choice"]), ("final", ".", choice))
            self.assertEqual(self.planner(self.final(rnd))[0], 0)  # the same Planner output both times
            self.assertIn("cf think save", self.status()["next_action"])
            out = self.ok("think", "save", self.s, "--to", to)
            self.assertEqual(out["kind"], "spec")
            self.assertIn("cf start --spec" if choice == "execute" else "stop", out["next_action"])
            texts.append((self.repo / to).read_bytes())
        self.assertEqual(texts[0], texts[1])
        sp = __import__("councilflow.spec", fromlist=["parse"]).parse(texts[0].decode(), "a")
        self.assertEqual((sp["base_commit"], sp["think_session"]), (self.git("rev-parse", "HEAD").strip(), self.s))
        self.assertEqual(self.ok("start", "--spec", "docs/specs/b.md")["spec"], "planner/SPEC.md")  # and it runs

    def test_final_rules(self):
        from test_spec import spec_md
        self.drafted()
        self.refused("think", "dispatch", self.s, "--final", contains="no current approval")
        self.refused("think", "save", self.s, "--to", "docs/x.md", contains="no current final output")
        self.assertIn("workdir is required", self.lead("approval", {"choice": "execute"})[1]["error"])
        self.lead("approval", {"choice": "execute", "workdir": "web"})
        self.assertIn("the Owner chose 'web'", self.planner(self.final())[1]["error"])
        self.assertIn("return the spec", self.planner(self.final(notes="# n"))[1]["error"])
        self.assertIn("cf stamps them", self.planner(self.final(spec=spec_md(base_commit="a" * 40)))[1]["error"])
        # anything the Owner says after the approval outdates it, and the draft: converge and ask again
        self.lead("approval", {"choice": "execute", "workdir": "."})
        self.planner(self.final())
        self.ok("think", "record", self.s, "--kind", "owner", "--from", self.jfile("o.txt", "wait, one more thing"))
        self.refused("think", "save", self.s, "--to", "docs/x.md", contains="no current final output")
        self.assertIn("current spec draft", self.lead("approval", {"choice": "execute", "workdir": "."})[1]["error"])
        self.assertIn("--converge", self.status()["next_action"])

    def test_notes_only_on_just_thinking_and_rejected_by_exec(self):
        self.lead("approval", {"choice": "notes"})  # needs no draft: the Owner said they are just thinking
        self.assertIn("return notes", self.planner(self.final(1))[1]["error"])
        self.assertEqual(self.planner(self.final(1, notes="# Ideas\n- a site\n"))[0], 0)
        out = self.ok("think", "save", self.s, "--to", "docs/plans/site.md")
        self.assertEqual(out["kind"], "notes")
        text = (self.repo / "docs/plans/site.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(f"<!-- cf3-notes-1 session={self.s} -->\n# Ideas"))
        self.refused("start", "--spec", "docs/plans/site.md", contains="think notes, not an executable spec")
        self.refused("review", "start", "docs/plans/site.md", contains="think notes")
        # even notes that happen to carry a cf-spec block cannot run
        from test_spec import spec_md
        self.write("docs/plans/sneaky.md", f"<!-- cf3-notes-1 session=x -->\n{spec_md()}")
        self.refused("start", "--spec", "docs/plans/sneaky.md", contains="think notes")
        # notes saved the 3.1 way (--from) are marked too
        self.write("n.md", "# old notes\n")
        self.ok("think", "save", "--from", str(self.repo / "n.md"), "--to", "docs/plans/old.md")
        self.refused("start", "--spec", "docs/plans/old.md", contains="think notes")

        # reopen the notes as the seed of a new session
        out = self.ok("think", "start", "--seed", "docs/plans/site.md", "--owner-from", self.jfile("o.txt", "go on"))
        new = out["session"]
        self.ok("think", "record", new, "--kind", "autonomy", "--from", self.jfile("a.json", {"level": 1}))
        snap = Path(self.ok("think", "dispatch", new)["snapshot"]).read_text(encoding="utf-8")
        self.assertIn(f"Seed notes: docs/plans/site.md from session {self.s}; background", snap)
        self.refused("think", "start", "--seed", "calc.py", contains="not CouncilFlow think notes")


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
        for want in ("cf think start --owner-from -", "--kind autonomy", "cf think dispatch", "cf think record",
                     "cf think dispatch <session> --converge", "BLOCKER",
                     "Save it for now, or execute it now?", "--kind approval", "cf think dispatch <session> --final",
                     "cf think save <session> --to <path>", "just thinking", "--seed",
                     "never write items", "--kind accept", "budget_extend"):
            self.assertIn(want, self.think)

    def test_planner_owns_items_and_explores_by_level(self):
        self.assertNotIn("do not run a separate brainstorm", self.planner)
        for want in ("you own the items", "Explore only `creative` items", "passes **all four** tests",
                     "At most **3** `added` items", "cf3-think-1", "saved <path>", "snapshot path",
                     '"mode": "converge"', "A blocker is never for `added` or `optional` items",
                     '"mode": "final"', "cf stamps them"):
            self.assertIn(want, self.planner)
