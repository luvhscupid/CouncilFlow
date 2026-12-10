# R3: the plugin archive builds reproducibly, equals the committed dist zip, and ships no v1 content.
import hashlib, subprocess, sys, tempfile, zipfile; sys.path.insert(0, "reports/2x-upgrade/checks")
from pathlib import Path
from mdtables import ROOT, fail
bad, shas = [], []
with tempfile.TemporaryDirectory() as t:
    for n in ("a", "b"):
        out = Path(t) / n / "councilflow-claude-plugin.zip"; out.parent.mkdir()
        r = subprocess.run([sys.executable, "tools/build_claude_plugin.py", "build", "--output", str(out)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode: fail([f"build failed: {r.stderr[-400:]}"])
        shas.append(hashlib.sha256(out.read_bytes()).hexdigest())
    names = zipfile.ZipFile(out).namelist()
dist = ROOT / "dist/councilflow-claude-plugin.zip"
if shas[0] != shas[1]: bad.append("two builds differ")
if shas[0] != hashlib.sha256(dist.read_bytes()).hexdigest(): bad.append("committed dist zip differs from a fresh build")
if shas[0] not in (ROOT / "dist/councilflow-claude-plugin.zip.sha256").read_text(encoding="utf-8"): bad.append(".sha256 sidecar does not match")
bad += [f"v1 entry in archive: {n}" for n in names if "skills/run/" in n or "/council-" in n or "council-flow" in n]
print(f"sha256={shas[0]} entries={len(names)}")
fail(bad)
