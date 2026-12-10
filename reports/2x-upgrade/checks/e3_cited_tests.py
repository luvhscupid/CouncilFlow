# E3: every test cited in execution-model.md (at least 10 distinct) passes in one unittest run.
import subprocess, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, REF, fail
p = ROOT / "docs/technical/execution-model.md"
refs = sorted(set(REF.findall(p.read_text(encoding="utf-8")))) if p.is_file() else []
if len(refs) < 10: fail([f"only {len(refs)} distinct tests cited (need >= 10)"])
r = subprocess.run([sys.executable, "-m", "unittest", *[f"{f[:-3]}.{c}.{t}" for f, c, t in refs]], cwd=ROOT / "tests",
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(f"cited={len(refs)} rc={r.returncode}"); print(r.stderr[-1500:])
fail([] if r.returncode == 0 else ["cited tests failed"])
