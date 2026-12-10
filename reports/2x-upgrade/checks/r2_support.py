# R2: docs/technical/support.md states platform support, install, upgrade, limitations; versions agree.
import json, re, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, section, fail
p = ROOT / "docs/technical/support.md"
if not p.is_file(): fail(["docs/technical/support.md missing"])
t = p.read_text(encoding="utf-8"); bad = []
for s in ("Supported platforms", "Install", "Upgrade", "Limitations"):
    if not section(t, s).strip(): bad.append(f"section '## {s}' missing or empty")
plat = section(t, "Supported platforms")
if "Windows" not in plat or not re.search(r"(Linux|macOS).{0,80}not (supported|tested)|not (supported|tested).{0,80}(Linux|macOS)", plat, re.S):
    bad.append("Supported platforms must name Windows and say Linux/macOS are not supported or not tested (D-09)")
lim = section(t, "Limitations")
for d in ("trust-model.md", "execution-model.md"):
    if d not in lim: bad.append(f"Limitations must link {d}")
ver = json.loads((ROOT / "plugins/councilflow/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
for f in ("RELEASE.md", "docs/technical/support.md"):
    found = set(re.findall(r"\b2\.\d+\.\d+\b", (ROOT / f).read_text(encoding="utf-8")))
    if ver not in found: bad.append(f"{f} does not state plugin version {ver}")
if "support.md" not in (ROOT / "docs/technical/README.md").read_text(encoding="utf-8"): bad.append("docs/technical/README.md lacks a support.md row")
fail(bad)
