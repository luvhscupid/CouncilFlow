# R4: docs/technical/responsibility-map.md maps every plugin module, generated output and duplicated schema; criterion shapes list `timeout`.
import re, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, section, table, fail
p = ROOT / "docs/technical/responsibility-map.md"
if not p.is_file(): fail(["docs/technical/responsibility-map.md missing"])
t = p.read_text(encoding="utf-8"); bad = []
hdr, rows = table(section(t, "Modules"))
if hdr != ["Module", "Responsibility", "State it owns", "Tests"]: bad.append(f"Modules header {hdr}")
mods = {f.relative_to(ROOT).as_posix() for f in (ROOT / "plugins/councilflow").rglob("*.py")}
listed = {m for r in rows for m in re.findall(r"`([\w/.-]+\.py)`", r[0])}
bad += [f"Modules misses {m}" for m in sorted(mods - listed)] + [f"Modules lists missing file {m}" for m in sorted(listed - mods)]
hdr, rows = table(section(t, "Generated outputs"))
if hdr != ["Output", "Source", "Generator", "Check"]: bad.append(f"Generated outputs header {hdr}")
if not any("councilflow-claude-plugin.zip" in r[0] for r in rows): bad.append("Generated outputs lacks the dist zip")
hdr, rows = table(section(t, "Schema duplication"))
if hdr != ["Schema", "Canonical owner", "Copies", "Status"]: bad.append(f"Schema duplication header {hdr}")
if not any("criteri" in r[0].lower() for r in rows): bad.append("Schema duplication lacks the criterion shape")
for f in ("plugins/councilflow/agents/flow-planner.md", "plugins/councilflow/agents/flow-planner-adhd.md",
          "plugins/councilflow/skills/flow/templates/planner.md", "plugins/councilflow/skills/brief/SKILL.md"):
    q = ROOT / f
    if not q.is_file(): bad.append(f"{f} missing"); continue
    if "timeout" not in q.read_text(encoding="utf-8"): bad.append(f"{f}: criterion shape does not mention the optional timeout")
fail(bad)
