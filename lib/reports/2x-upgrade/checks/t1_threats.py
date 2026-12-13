# T1: docs/technical/trust-model.md has a complete threat register whose test references resolve.
import sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, REF, section, table, test_exists, fail
doc = ROOT / "docs/technical/trust-model.md"
if not doc.is_file(): fail(["docs/technical/trust-model.md missing"])
hdr, rows = table(section(doc.read_text(encoding="utf-8"), "Threat register"))
want = ["ID", "Threat", "Attacker capability", "Boundary", "Existing mitigation", "Residual risk", "Guarantee", "In scope", "Tests"]
bad = [] if hdr == want else [f"threat table header {hdr} != {want}"]
THREATS = ["accidental", "misleading", "impersonation", "replay", "stale", "not applied", "unsafe criterion", "descendant", "concurrent", "compromise"]
ids = [r[0] for r in rows if r]
if ids != [f"T-{i:02d}" for i in range(1, 11)]: bad.append(f"threat ids must be T-01..T-10 in order, got {ids}")
for key in THREATS:
    if not any(key in r[1].lower() for r in rows if len(r) > 1): bad.append(f"no threat row covers {key!r}")
for r in rows:
    if len(r) != len(want): bad.append(f"row {r[:1]} has {len(r)} cells"); continue
    if any(not c for c in r): bad.append(f"{r[0]} has an empty cell")
    if r[7].lower() not in ("yes", "no"): bad.append(f"{r[0]} In scope must be yes or no")
    refs = REF.findall(r[8])
    if r[7].lower() == "yes" and not refs: bad.append(f"{r[0]} is in scope but cites no test as `file.py::Class::test_name`")
    if r[7].lower() == "no" and not refs and "none" not in r[8].lower(): bad.append(f"{r[0]} out of scope: Tests must cite a test or say none (reason)")
    bad += [f"{r[0]} cites missing test {f}::{c}::{t}" for f, c, t in refs if not test_exists(f, c, t)]
fail(bad)
