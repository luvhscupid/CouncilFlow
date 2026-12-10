# E4: tests that need symlink privilege skip with a stated reason on a host that cannot create symlinks, instead of erroring;
# where symlinks work they still run and pass.
import os, re, subprocess, sys, tempfile
from pathlib import Path
NAMES = ["test_journal.JournalTests.test_missing_mismatched_symlink_and_fifo_artifacts_fail_closed",
         "test_flow_integrity.MutationGateTests.test_a_symlinked_directory_cannot_lead_outside_the_copy",
         "test_flow_mutation_isolation.ChangedFilesTests.test_a_symlink_out_of_the_repository_is_an_invalid_report"]
with tempfile.TemporaryDirectory() as t:
    try: os.symlink(Path(t) / "x", Path(t) / "l"); can = True
    except OSError: can = False
r = subprocess.run([sys.executable, "-m", "unittest", "-v", *NAMES], cwd="tests", capture_output=True, text=True, encoding="utf-8", errors="replace")
out = r.stderr
print(f"host_can_symlink={can} rc={r.returncode}"); print(out[-1200:])
bad = []
if re.search(r"^(ERROR|FAIL):", out, re.M): bad.append("a symlink test errored or failed")
if can and "skipped" in out: bad.append("host can create symlinks but a symlink test was skipped")
if not can and len(re.findall(r"skipped '[^']*symlink[^']*'", out, re.I)) < 1: bad.append("no skip names symlink privilege as its reason")
if not re.search(r"^Ran 3 tests", out, re.M): bad.append("the three named symlink tests did not all load")
for m in bad: print("FAIL:", m)
sys.exit(1 if bad else 0)
