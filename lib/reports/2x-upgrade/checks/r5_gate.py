# R5: the release-gate report gives every upgrade-plan ledger task a status and evidence.
import re, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, section, table, fail
COUNTS = {0: 12, 1: 8, 2: 10, 3: 8, 4: 8, 5: 8, 6: 8, 7: 7, 8: 8, 9: 9}
IDS = [f"P{p}-{i:02d}" for p, n in COUNTS.items() for i in range(1, n + 1)]
p = ROOT / "reports/2x-upgrade/RELEASE-GATE.md"
if not p.is_file(): fail(["reports/2x-upgrade/RELEASE-GATE.md missing"])
hdr, rows = table(section(p.read_text(encoding="utf-8"), "Task ledger"))
bad = [] if hdr == ["ID", "Task", "Status", "Evidence"] else [f"header {hdr}"]
if [r[0] for r in rows] != IDS: bad.append("rows must be exactly the 86 ledger IDs P0-01..P9-09 in order")
OK = {"done", "deferred", "out of scope", "not run", "owner"}
for r in rows:
    if len(r) != 4 or r[2].lower() not in OK or not r[3].strip(): bad.append(f"{r[0]}: status must be one of {sorted(OK)} with evidence")
fail(bad)
