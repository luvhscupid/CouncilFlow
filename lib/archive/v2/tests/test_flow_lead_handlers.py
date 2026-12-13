"""Lead instruction integrity: SKILL.md has one handler per CF action and keeps its load-bearing rules.

Documentation assertions only; CF runtime behaviour (nonce, FAIL lock, mutation exit codes, capability gates) is
tested elsewhere.
"""
import ast
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
FLOW = ROOT / "plugins/councilflow/skills/flow"
SKILL = FLOW / "SKILL.md"
CF = FLOW / "scripts/cf.py"
GATES = FLOW / "scripts/cfgates.py"  # next_action and evaluate_attempt live here since the cf.py split (plan 7.3)


def cf_actions() -> set[str]:
    """Every literal `{"action": ...}` inside next_action and evaluate_attempt (the only functions that build actions)."""
    found = set()
    body = [n for f in (CF, GATES) for n in ast.parse(f.read_text(encoding="utf-8")).body]
    for fn in (n for n in body if isinstance(n, ast.FunctionDef) and n.name in ("next_action", "evaluate_attempt")):
        for node in ast.walk(fn):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "action" and isinstance(v, ast.Constant):
                        found.add(v.value)
    return found


def handlers(text: str) -> list[str]:
    return re.findall(r"^### ACTION: `([a-z_]+)`\s*$", text, re.M)


def section(text: str, action: str) -> str:
    m = re.search(rf"^### ACTION: `{action}`\s*$(.*?)(?=^##)", text, re.M | re.S)
    return m.group(1) if m else ""


# each group passes if any one of its accepted phrasings is present (case-insensitive)
REQUIRED = {
    "never retype role JSON": ["never retype role json"],
    "never fix Worker code": ["never fix its code yourself", "never fix worker code yourself"],
    "nonce": ["echo the nonce", "fresh nonce"],
    "FAIL lock": ["locked to fail"],
    "regression_guard": ["regression_guard"],
    "save-json": ["cf save-json"],
    "host-evidence": ["cf host-evidence"],
    "model-evidence": ["cf model-evidence"],
    "stop and report": ["stop and report"],
    "never substitute": ["never substitute"],
    "independent Verifier": ["verifier stays independent"],
    "CF validates verdicts": ["cf validates the verdict", "cf is the sole validator"],
    "no Lead verdict validation": ["never approve a verdict yourself", "do not validate, reinterpret"],
    "no manual artifact repair": ["never repair, reconstruct, move, delete or overwrite"],
    "no Worker-report replacement": ["no supported operation to replace the worker report"],
}


class LeadHandlers(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_every_cf_action_has_exactly_one_handler(self):
        actions, docs = cf_actions(), handlers(self.text)
        self.assertGreaterEqual(len(actions), 10, f"action extraction looks broken: {sorted(actions)}")
        missing = sorted(actions - set(docs))
        duplicate = sorted(a for a, c in Counter(docs).items() if c > 1)
        extra = sorted(set(docs) - actions)
        self.assertEqual((missing, duplicate, extra), ([], [], []),
                         f"Missing handlers: {missing}; Duplicate handlers: {duplicate}; Undocumented handlers: {extra}")

    def test_load_bearing_instructions_present(self):
        low = self.text.lower()
        missing = [name for name, alts in REQUIRED.items() if not any(a in low for a in alts)]
        self.assertEqual(missing, [], f"Missing required instruction concepts: {missing}")

    def test_mutation_exit2_stops_instead_of_repairing_the_report(self):
        mut = section(self.text, "run_mutation").lower()
        self.assertIn("no supported operation to replace the worker report", mut)
        self.assertIn("stop and report", mut)
        self.assertIn("do not edit, move, or overwrite it", mut)
        self.assertNotIn("have the worker fix the report", self.text.lower(), "Mutation exit-2 recovery promise still present")

    def test_fix_invalid_distinguishes_supported_from_unsupported_recovery(self):
        fix = section(self.text, "fix_invalid")
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([a-z<>N-]+\.json)`[^|]*\|[^|]*\| (yes|no)\b", fix, re.M)}
        self.assertEqual(rows, {"verdict-a<N>.json": "yes", "draft.json": "yes", "report-a<N>.json": "no",
                                "packet-a<N>.json": "no", "baseline.json": "no", "check-a<N>.json": "no",
                                "mutation-a<N>.json": "no"})
        self.assertNotIn("use the errors and re-dispatch the role", self.text)

    def test_verifier_handler_transports_and_cf_validates(self):
        ver = section(self.text, "dispatch_verifier").lower()
        self.assertIn("original json unchanged", ver)
        self.assertIn("cf validates the verdict", ver)
        self.assertIn("follow that handler", ver)

    def test_verifier_recovery_keeps_the_fail_lock(self):
        fix = section(self.text, "fix_invalid")
        self.assertIn("locked to FAIL", fix)
        self.assertIn("never a re-rolled PASS", fix)

    def test_lead_model_pin_unchanged(self):
        front = self.text.split("---", 2)[1]
        self.assertRegex(front, r"(?m)^model: sonnet$", "Lead model/effort pin changed unexpectedly")
        self.assertRegex(front, r"(?m)^effort: medium$", "Lead model/effort pin changed unexpectedly")


if __name__ == "__main__":
    unittest.main()
