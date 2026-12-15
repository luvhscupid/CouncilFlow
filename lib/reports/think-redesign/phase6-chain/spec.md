# Spec: fix calc.add and add calc.sub

Owner request (E1): "calc's add is broken, fix it. and add a sub function while you're at it"
Owner approval (E8): execute, workdir `.`

## Items
- I1 [core · build]: `calc.add(a, b)` returns the sum `a + b` (today it returns `a - b`).
- I2 [core · build]: `calc.py` provides `sub(a, b)` that returns the difference `a - b`.
- I3 [optional · build, not approved]: unittest file. Excluded from this spec.

## Decisions and defaults (accepted E7)
- D1: Workdir is `.` (the repository root, where calc.py lives); confirmed by the Owner at E8. [I1, I2]
- D2: No test file is added: I3 stays optional and unapproved, so writes is calc.py only and verification uses the inline assert commands. [I1, I2]
- D3: sub is a plain module-level function appended after add, with the same (a, b) signature and no type checks or docstring; it returns a - b. [I2]
- D4: Criteria commands use the `python` interpreter on PATH, run from the repository root. [I1, I2]

## Constraints
- C1: Autonomy level 1: plain fix, no exploration.
- C2: Keep the change minimal and inside calc.py (I3 not approved).

## Current state (verified by reading calc.py, 2026-12-15)
`calc.py` (repo root, the only source file) is two lines:
```python
def add(a, b):
    return a - b
```
Root cause of I1: line 2 uses `-` instead of `+`. There is no `sub`, no tests, no package layout, and no other callers of `add` in the repo.

## Steps for the Worker
1. In `calc.py` line 2, change `return a - b` to `return a + b` (I1). Do not change the signature of `add`.
2. Append to `calc.py`, after `add`, separated by blank lines:
```python
def sub(a, b):
    return a - b
```
   (I2). No type checks, docstrings or other functions are required.
3. Do not create or modify any other file (C2; I3 is not approved).
4. Run both criteria commands from the repository root; both must exit 0.

Expected final `calc.py`:
```python
def add(a, b):
    return a + b


def sub(a, b):
    return a - b
```
(One or two blank lines between the functions are both acceptable.)

## Criteria
Both commands fail on the current code (AC1: `add(2, 3)` returns -1; AC2: `calc` has no attribute `sub`).

```json cf-spec
{
  "schema": "cf3-spec-1",
  "task": "Fix calc.add so it returns a + b (I1) and add calc.sub(a, b) returning a - b (I2), changing only calc.py.",
  "workdir": ".",
  "criteria": [
    {
      "id": "AC1",
      "text": "calc.add returns the sum of its arguments (I1).",
      "command": "python -c \"import calc; assert calc.add(2, 3) == 5 and calc.add(-1, 1) == 0 and calc.add(0, 0) == 0\""
    },
    {
      "id": "AC2",
      "text": "calc.sub exists and returns a - b (I2).",
      "command": "python -c \"import calc; assert calc.sub(5, 3) == 2 and calc.sub(3, 5) == -2 and calc.sub(0, 0) == 0\""
    }
  ],
  "writes": [
    "calc.py"
  ],
  "skills": [],
  "think_session": "001_2026-12-15_0336",
  "base_commit": "52d07172ae7d595c2bbd51b0ab46b3635726a7fd"
}
```
