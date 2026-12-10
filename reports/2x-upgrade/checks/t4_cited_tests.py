# T4: every test cited in trust-model.md runs and passes (one unittest process).
import subprocess, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, REF, fail
p = ROOT / "docs/technical/trust-model.md"
refs = sorted(set(REF.findall(p.read_text(encoding="utf-8")))) if p.is_file() else []
if len(refs) < 12: fail([f"only {len(refs)} distinct tests cited (need >= 12)"])
names = [f"{f[:-3]}.{c}.{t}" for f, c, t in refs]
r = subprocess.run([sys.executable, "-m", "unittest", *names], cwd=ROOT / "tests", capture_output=True, text=True, encoding="utf-8", errors="replace")
print(f"cited={len(names)} rc={r.returncode}"); print(r.stderr[-1500:])
fail([] if r.returncode == 0 else ["cited tests failed"])
