# T2: the completion contract lists the plan's 12 conditions, each with a cf.py enforcer and an existing negative test.
import ast, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, REF, section, table, test_exists, fail
text = (ROOT / "docs/technical/trust-model.md").read_text(encoding="utf-8") if (ROOT / "docs/technical/trust-model.md").is_file() else ""
hdr, rows = table(section(text, "Completion contract"))
want = ["#", "Condition", "Enforced by", "Negative tests"]
bad = [] if hdr == want else [f"completion table header {hdr} != {want}"]
if [r[0] for r in rows] != [str(i) for i in range(1, 13)]: bad.append("completion rows must be numbered 1..12")
src = ROOT / "plugins/councilflow/skills/flow/scripts"
funcs = set()
for f in ("cf.py", "cfcaps.py", "cfmutation.py"):
    funcs |= {n.name for n in ast.walk(ast.parse((src / f).read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)}
import re
for r in rows:
    if len(r) != 4: bad.append(f"row {r[:1]} has {len(r)} cells"); continue
    named = re.findall(r"`(\w+)\(\)`", r[2])
    if not named: bad.append(f"condition {r[0]}: Enforced by must name a function as `name()`")
    bad += [f"condition {r[0]}: {n}() is not a function in cf.py/cfcaps.py/cfmutation.py" for n in named if n not in funcs]
    refs = REF.findall(r[3])
    if not refs: bad.append(f"condition {r[0]}: no negative test cited")
    bad += [f"condition {r[0]} cites missing test {f}::{c}::{t}" for f, c, t in refs if not test_exists(f, c, t)]
fail(bad)
