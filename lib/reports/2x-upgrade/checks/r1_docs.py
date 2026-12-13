# R1: active docs reference no removed v1 path or command, and their relative links resolve.
import re, sys; sys.path.insert(0, "reports/2x-upgrade/checks")
from mdtables import ROOT, fail
ACTIVE = [ROOT / n for n in ("README.md", "RELEASE.md", "AGENTS.md", "CLAUDE.md", "docs/councilflow-2.0.md")]
ACTIVE += sorted((ROOT / "docs/technical").glob("*.md")) + sorted((ROOT / "plugins/councilflow").rglob("*.md"))
GONE = re.compile(r"\.agents/skills|/councilflow:run|\.codex/agents|skills/run/|v1-lexical|build_release\.py|dist/council-flow\.zip|frozen legacy")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
bad = []
for p in ACTIVE:
    rel = p.relative_to(ROOT).as_posix()
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        # findings tables may quote the stale text they record
        if GONE.search(line) and not re.search(r"archive|v1-final|\| F-\d+ \|", line, re.I):
            bad.append(f"{rel}:{i} references a removed v1 path or command")
        for t in LINK.findall(line):
            if not re.match(r"[a-z]+:", t) and not (p.parent / t).exists():
                bad.append(f"{rel}:{i} broken link {t}")
fail(bad)
