# E2: docs/technical/execution-model.md inventories every process creation in the plugin and maps run states and failure scenarios to tests.
import ast, re, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, REF, section, table, test_exists, fail
p = ROOT / "docs/technical/execution-model.md"
if not p.is_file(): fail(["docs/technical/execution-model.md missing"])
text = p.read_text(encoding="utf-8"); bad = []
# 1. process inventory covers every subprocess/os.system call site, keyed file.py::function()
sites = set()
for f in (ROOT / "plugins/councilflow").rglob("*.py"):
    tree = ast.parse(f.read_text(encoding="utf-8"))
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for c in ast.walk(fn):
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name) and \
               (c.func.value.id, c.func.attr) in {("subprocess", a) for a in ("run", "Popen", "call", "check_call", "check_output")} | {("os", "system"), ("os", "popen")}:
                sites.add(f"{f.name}::{fn.name}()")
hdr, rows = table(section(text, "Process inventory"))
want = ["Location", "Command source", "Trust", "Shell", "Working directory", "Environment", "Timeout", "Cleanup", "Evidence"]
if hdr != want: bad.append(f"Process inventory header {hdr} != {want}")
listed = {m for r in rows for m in re.findall(r"`([\w.]+\.py::\w+\(\))`", r[0])}
bad += [f"process inventory misses call site {s}" for s in sorted(sites - listed)]
bad += [f"process inventory lists {s}, which creates no process" for s in sorted(listed - sites)]
bad += [f"inventory row {r[0]} has an empty cell" for r in rows if any(not c for c in r)]
# 2. run states
hdr, rows = table(section(text, "Run states"))
if hdr != ["State", "Implemented as", "Tests"]: bad.append(f"Run states header {hdr}")
STATES = ["Created", "Preflight", "Planning", "Worker dispatched", "Worker completed", "Verifier dispatched", "Verification completed",
          "Retry requested", "Blocked", "Failed", "Verified", "Interrupted"]
if [r[0] for r in rows] != STATES: bad.append(f"Run states rows must be {STATES}")
for r in rows:
    refs = REF.findall(r[2]) if len(r) > 2 else []
    if not refs and "not implemented" not in (r[1] if len(r) > 1 else "").lower(): bad.append(f"state {r[0]}: no test and not marked not implemented")
    bad += [f"state {r[0]} cites missing test {f}::{c}::{t}" for f, c, t in refs if not test_exists(f, c, t)]
# 3. failure scenarios
hdr, rows = table(section(text, "Failure scenarios"))
if hdr != ["Scenario", "Behaviour", "Status", "Tests"]: bad.append(f"Failure scenarios header {hdr}")
SCEN = ["crash during dispatch", "crash during evidence write", "crash during finalization", "duplicate dispatch", "duplicate verdict",
        "stale lock", "concurrent run creation", "concurrent writes", "partial report", "corrupted state", "restart after interruption",
        "timeout with descendants"]
names = [r[0].lower() for r in rows]
bad += [f"Failure scenarios lacks {s!r}" for s in SCEN if s not in names]
for r in rows:
    if len(r) != 4: bad.append(f"scenario {r[0]} has {len(r)} cells"); continue
    if r[2].lower() not in ("tested", "documented limitation", "not applicable"): bad.append(f"scenario {r[0]}: Status must be tested, documented limitation or not applicable")
    refs = REF.findall(r[3])
    if r[2].lower() == "tested" and not refs: bad.append(f"scenario {r[0]} is tested but cites no test")
    bad += [f"scenario {r[0]} cites missing test {f}::{c}::{t}" for f, c, t in refs if not test_exists(f, c, t)]
fail(bad)
