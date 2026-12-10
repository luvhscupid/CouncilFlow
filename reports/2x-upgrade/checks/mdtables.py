"""Shared helpers for the 2.x upgrade criterion checks: markdown sections, tables and test references."""
import ast, re, sys
from pathlib import Path
ROOT = Path.cwd()
REF = re.compile(r"`(test_[\w]+\.py)::(\w+)::(test_\w+)`")

def section(text, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None

def table(body):
    rows = [l.strip() for l in (body or "").splitlines() if l.strip().startswith("|")]
    if len(rows) < 2: return [], []
    split = lambda l: [c.strip() for c in l.strip("|").split("|")]
    return split(rows[0]), [split(r) for r in rows[2:]]

def test_exists(f, cls, fn):
    p = ROOT / "tests" / f
    if not p.is_file(): return False
    for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            return any(isinstance(b, ast.FunctionDef) and b.name == fn for b in node.body)
    return False

def fail(msgs):
    for m in msgs: print("FAIL:", m)
    print("ok" if not msgs else f"{len(msgs)} problem(s)")
    sys.exit(1 if msgs else 0)
