# T3: trust-model.md defines evidence classes, the capability lifecycle and the nonce/independence limits; 2.0 doc is current.
import sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, section, table, fail
p = ROOT / "docs/technical/trust-model.md"
text = p.read_text(encoding="utf-8") if p.is_file() else ""
bad = []
hdr, rows = table(section(text, "Evidence classes"))
classes = [r[0].lower() for r in rows]
for c in ("agent-asserted", "workflow-recorded", "host-observed", "independently validated"):
    if c not in classes: bad.append(f"Evidence classes table lacks row {c!r}")
lc = (section(text, "Capability lifecycle") or "")
for s in ("DECLARED", "RESOLVED", "LOADED", "APPLIED", "VALIDATED", "CONFIGURED", "PRELOADED", "OBSERVED"):
    if s not in lc: bad.append(f"Capability lifecycle does not reconcile {s}")
nonce = (section(text, "Nonce and independence") or "").lower()
for w in ("secrets.token_hex", "not", "authorship", "replay"):
    if w not in nonce: bad.append(f"Nonce and independence section does not mention {w!r}")
two = (ROOT / "docs/councilflow-2.0.md").read_text(encoding="utf-8")
if "v1-lexical" in two or "v1 package" in two: bad.append("docs/councilflow-2.0.md still describes the removed v1 router")
if "technical/trust-model.md" not in two: bad.append("docs/councilflow-2.0.md does not link technical/trust-model.md")
fail(bad)
