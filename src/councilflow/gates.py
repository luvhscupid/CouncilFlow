"""Gates over the run directory. Each names the failure it prevents (02-architecture §5); no row there, no gate here."""
from __future__ import annotations

from pathlib import Path
import re

from . import artifacts, mutation
from .snapshot import (CACHE_DIRS, blocking, changes_since_start, content_id, git, head_state, index_head_problems, nested_repo,
                       overlooked, sensitive)
from .state import Refused, file_sha, load, sha

# Logical artifact names (05-spec) -> run-relative paths (12-owner-additions OD-2).
FOLDERS = {"packet": ("lead", "PACKET"), "report": ("worker", "REPORT"), "verdict": ("verifier", "VERDICT"),
           "plan": ("planner", "PLAN"), "slices": ("planner", "SLICES"), "check": ("cf", "CHECK"),
           "dispatch": ("cf", "DISPATCH"), "mutation": ("cf", "MUTATION")}
SNAPSHOT, HOST, SKILLS, START_FILES, BASELINE = ("cf/START-SNAPSHOT.json", "cf/HOST.json", "cf/SKILLS-SNAPSHOT.json",
                                                 "cf/start-files", "baseline.json")
LOGICAL = re.compile(r"(packet|report|verdict|plan|slices|check|dispatch|mutation)-a(\d+)\.json")


def art(kind: str, n: int) -> str:
    folder, name = FOLDERS[kind]
    return f"{folder}/{name}-{n}.json"


def need(cond, msg):
    if not cond:
        raise Refused(msg)


def root_of(d: Path) -> Path:
    return Path(load(Path(d) / SNAPSHOT)["root"])


def pin(baseline: dict, packet: dict) -> None:
    # Prevents: a Worker or retry silently dropping or weakening the pinned criteria (invariant 1).
    need(packet["criteria_sha256"] == baseline["sha256"],
         "packet criteria_sha256 does not match the pinned criteria in baseline.json")


def planner_skip(baseline: dict, packet: dict, d: Path) -> None:
    # Prevents: skipping planning on a task that is too large or has criteria no command can check.
    if packet["planner"] == "skipped":
        need(all(c.get("command") for c in baseline["criteria"]) and len(packet["writes"]) <= 3,
             "the Planner may be skipped only when every criterion has a command and the packet names at most 3 files")
    else:
        need(any((Path(d) / "planner").glob("PLAN-*.json")) or any((Path(d) / "planner").glob("SLICES-*.json")),
             "packet says planner: used but no plan was saved")


def ignored_writes(root: Path, packet: dict) -> list[str]:
    """Files the packet lists that git ignores and doesn't track: no check can see them and no commit carries them."""
    out = []
    for w in packet["writes"]:  # one call per path: git gives up on the whole list when one path is unusual
        if git(root, "check-ignore", "-q", "--", w).returncode == 0:
            out.append(w)
    return out


def unseen_write(root: Path, w: str, replacing=()) -> str | None:
    """Why no check could see a change to `w`, for the paths git itself never reports. `replacing`: paths the packet lists
    too, so a link among them may be on its way to becoming a folder."""
    block = blocking(root, w)
    if block and block[1] == "link" and block[0] not in replacing:
        return f"{w} (its folder {block[0]} is a link; list the real path)"
    if w.split("/")[0].lower() == ".git":
        return f"{w} (git's own folder)"
    return f"{w} (git was told to overlook its changes: `git update-index --no-skip-worktree --no-assume-unchanged`)" \
        if overlooked(root, w) else None


def left_out(root: Path, packet: dict, report: dict) -> list[str]:
    """Files the Worker says it changed that git ignores and the packet doesn't list."""
    names = [f for f in report["changed_files"] if f not in packet["writes"] and not CACHE_DIRS & set(f.split("/"))
             and f.split("/")[0] != ".councilflow" and (root / f).exists()]
    return ignored_writes(root, {"writes": names})


def scope(d: Path, packet: dict, frozen: dict | None = None) -> dict:
    """Changed paths since start vs the packet's writes, plus index/HEAD problems — from git and disk, not from a report.

    `frozen` (sliced runs): path -> hash of files earlier slices changed, recorded when the active slice opened.
    """
    root, snap = root_of(d), load(Path(d) / SNAPSHOT)
    changed = changes_since_start(root, snap)
    writes, frozen = set(packet["writes"]), frozen or {}
    # Prevents: unrequested edits outside the declared writes, caught from the tree rather than self-report.
    outside = [f for f in changed if f not in writes and (f not in frozen or content_id(root, f) != frozen[f])]
    # Prevents: a slice silently undoing an earlier slice's file back to its start content (M7 scope isolation).
    outside += [f for f in sorted(frozen) if f not in changed and f not in writes]
    problems = [f"changed outside the declared writes: {', '.join(outside)}"] if outside else []
    problems += [f"declared write {w!r} resolves outside the repository" for w in sorted(writes)
                 if not (root / w).resolve().is_relative_to(root)]
    # Prevents: a run ending verified on a file that a commit, and so a fresh clone, would not have.
    problems += [f"the packet lists {w}, which is in its own git repository ({nested_repo(root, w)}), so this one never commits it"
                 for w in sorted(writes) if nested_repo(root, w)]
    problems += [f"no check can see changes to {why}" for why in (unseen_write(root, w) for w in sorted(writes)) if why]
    problems += [f"the packet lists {w}, which git ignores, so nobody else would get it" for w in ignored_writes(root, packet)]
    problems += index_head_problems(root, snap)
    return {"changed": changed, "outside": outside, "problems": problems}


def tree_hashes(d: Path, packet: dict) -> dict:
    root, snap = root_of(d), load(Path(d) / SNAPSHOT)
    names = sorted(set(changes_since_start(root, snap)) | set(packet["writes"]))
    return {n: content_id(root, n) for n in names}


def moved(a: dict, b: dict) -> list[str]:
    """Paths whose hash differs between two tree_hashes results."""
    return sorted(n for n in set(a) | set(b) if a.get(n) != b.get(n))


def unchanged_since(d: Path, packet: dict, recorded: dict, what: str) -> None:
    # Prevents: edits after the check ran or after the Verifier was dispatched riding on an earlier result.
    diff = moved(tree_hashes(d, packet), recorded)
    need(not diff, f"files changed since {what}: {', '.join(diff)}")


def written_files(d: Path, packet: dict, names) -> dict | None:
    """Files the test runs wrote, sorted by the way out: a line for git's local exclude list (new files no packet lists),
    a fresh start (untracked files that were there before the run), or a command that writes elsewhere (the rest)."""
    root, snap = root_of(d), load(Path(d) / SNAPSHOT)
    out = {"exclude": [], "restart": [], "command": []}
    for n in sorted(names):
        # an exclude line does nothing for a key file (reported even when ignored), in another repository, or against a `!` rule
        rule = git(root, "check-ignore", "-v", "--no-index", "--", n).stdout.decode("utf-8", "replace")
        forced = re.match(r"[^\t]*\.gitignore:\d+:!", rule)
        if n in packet["writes"] or sensitive(n) or nested_repo(root, n) or forced or git(root, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", n).returncode == 0:
            out["command"].append(n)
        else:
            out["restart" if n in snap["files"] else "exclude"].append(n)
    if not any(out.values()):
        return None
    where = git(root, "rev-parse", "--git-path", "info/exclude").stdout.decode("utf-8", "replace").strip()
    return dict(out, exclude_file=(root / where).as_posix())


def exclude_line(name: str) -> str:
    """The gitignore pattern that matches exactly this path."""
    line = "/" + re.sub(r"([\\*?\[\]])", r"\\\1", name)
    return line[:-1] + "\\ " if line.endswith(" ") else line


def _some(items, limit: int) -> str:
    """As many whole items as fit; a cut-off path or pattern would be wrong advice."""
    out = ""
    for i, x in enumerate(items):
        if len(out) + len(x) > limit and out:
            return out + f" (+{len(items) - i} more)"
        out += (", " if out else "") + x
    return out


def written_advice(w: dict | None) -> str:
    """What to do about files the test runs write; without it the check, or the Verifier's own rerun, never settles."""
    if not w:
        return ""
    out = []
    if w["exclude"]:
        out.append(f"{_some(w['exclude'], 150)} appeared or changed while the tests ran. If the tests write it, tell the Owner and add "
                   f"{_some(['`' + exclude_line(n) + '`' for n in w['exclude']], 200)} to {w['exclude_file']} (a local list, never "
                   "committed; one path per line; if it has a different name every time, a pattern such as `/reports/*.xml`). If it is the Owner's own file, ask them")
    if w["restart"]:
        out.append(f"{_some(w['restart'], 150)} was there before the run and changes when the tests run: end the run as abandoned, add "
                   f"the file to {w['exclude_file']} and start again")
    if w["command"]:
        out.append(f"{_some(w['command'], 150)} changes while the commands run. If nobody is editing it, a command rewrites it every "
                   "time and has to write somewhere else, which needs a new run")
    return ". ".join(out)


def check_failures(check: dict) -> list[str]:
    return [r["id"] for r in check["results"] if r["exit_code"] != 0]


def _ref_exists(d: Path, root: Path, ref: str) -> bool:
    target = ref.split("#", 1)[0].replace("\\", "/")
    prefix = Path(d).resolve().relative_to(Path(root).resolve()).as_posix() + "/"
    if target.startswith(prefix):  # a run artifact written repo-relative (.councilflow/lib/runs/<run>/cf/CHECK-1.json)
        target = target[len(prefix):]
    m = LOGICAL.fullmatch(target)
    if m:
        return (Path(d) / art(m.group(1), int(m.group(2)))).is_file()
    if (Path(d) / target).is_file() and ".." not in target.replace("\\", "/").split("/"):
        return True
    try:
        if (root / artifacts.rel_path(target)).exists():
            return True
        at_line = re.fullmatch(r"(.+?):\d+(?:[-:]\d+)?", target)  # calc.py:3, the way people and tools name a line
        return bool(at_line) and (root / artifacts.rel_path(at_line.group(1))).is_file()
    except Refused:
        return False


def nonce_ok(v: dict, dispatch: dict) -> bool:
    """The verdict echoes the raw nonce; dispatch stores its hash (old dispatches keep the raw nonce)."""
    return sha(v["nonce"].encode("utf-8")) == (dispatch.get("nonce_sha256") or sha(dispatch["nonce"].encode("utf-8")))


def verdict(d: Path, run: dict, baseline: dict, v: dict) -> None:
    """Everything a verdict must satisfy to be accepted for the current attempt (invariants 2, 3, 4)."""
    n = run["attempt"]
    need(v["attempt"] == n, f"verdict is for attempt {v['attempt']}, the run is on attempt {n}")
    # Prevents: re-dispatching Verifiers to shop for a PASS after a FAIL (locked outcome, invariant 3).
    need(not (Path(d) / art("verdict", n)).exists(), f"attempt {n} already has a verdict; it is locked")
    disp = Path(d) / art("dispatch", n)
    need(disp.is_file(), f"no Verifier was dispatched for attempt {n}")
    dispatch = load(disp)
    # Prevents: stale, hand-written or cross-attempt verdicts (invariant 2).
    need(nonce_ok(v, dispatch), "verdict nonce does not match the dispatch for this attempt")
    packet = load(Path(d) / art("packet", n))
    unchanged_since(d, packet, dispatch["file_hashes"], "the Verifier was dispatched")
    ids = [c["id"] for c in baseline["criteria"]]
    got = [c["id"] for c in v["criteria"]]
    need(sorted(got) == sorted(ids), f"verdict must judge every criterion exactly once ({', '.join(ids)})")
    if v["outcome"] == "PASS":
        need(all(c["result"] == "pass" for c in v["criteria"]), "a PASS verdict cannot contain a failed criterion")
        check = load(Path(d) / art("check", n))
        # Prevents: treating a failing command as passed because a Verifier said so.
        need(not check_failures(check), f"a PASS verdict cannot stand against failing command checks: "
                                        f"{', '.join(check_failures(check))}")
    meaningfulness(d, run, baseline, v)


class Judged(Refused):
    """A PASS refused over the Verifier's own judgement of a command. `passes_anyway`: criteria it says need no change."""

    def __init__(self, msg: str, passes_anyway: list[str]):
        super().__init__(msg)
        self.passes_anyway = passes_anyway


def passes_anyway(v: dict) -> list[str]:
    """Criteria whose command, by the Verifier's judgement, would also pass without the change."""
    return [m["id"] for m in v["command_meaningfulness"] if m["would_fail_without_change"] == "no"]


def meaningfulness(d: Path, run: dict, baseline: dict, v: dict) -> None:
    # Prevents: tautological criterion commands passing without proving anything (05-spec §3).
    command_ids = [c["id"] for c in baseline["criteria"] if c.get("command")]
    got = [m["id"] for m in v["command_meaningfulness"]]
    need(sorted(got) == sorted(command_ids), "command_meaningfulness must have exactly one entry per command criterion "
         f"({', '.join(command_ids) or 'none'}); got {', '.join(got) or 'none'}")
    root = root_of(d)
    for m in v["command_meaningfulness"] if v["outcome"] == "PASS" else []:  # first: no other mistake may hide this answer
        if not m["meaningful"] or m["would_fail_without_change"] == "no":
            raise Judged(f"{m['id']}: a PASS cannot rest on a command the Verifier judged meaningless", passes_anyway(v))
    for m in v["command_meaningfulness"]:
        missing = [r for r in m["evidence_refs"] if not _ref_exists(d, root, r)]
        need(not missing, f"{m['id']}: evidence_refs point at nothing: {', '.join(missing)}")
        if v["outcome"] == "PASS":
            need(m["would_fail_without_change"] != "unclear" or run["settings"]["mutation_probe"],
                 f"{m['id']}: whether the command would fail without the change has to be found out, not guessed: a fresh Verifier "
                 "puts the start content in a copy outside the repository, runs the command there and says in `basis` what it saw")


def completion(d: Path, run: dict, baseline: dict) -> list[str]:
    """Every condition `end --outcome verified` needs (invariant 4); empty list means verified may be recorded."""
    d, n, errs = Path(d), run["attempt"], []

    def need_(cond, msg):
        if not cond:
            errs.append(msg)
    names = {k: d / art(k, n) for k in ("packet", "report", "check", "dispatch", "verdict")}
    for k, p in names.items():
        need_(p.is_file(), f"attempt {n} has no {k}")
    if errs:
        return errs
    packet, report, check, dispatch, v = (load(names[k]) for k in ("packet", "report", "check", "dispatch", "verdict"))
    need_(v["outcome"] == "PASS", f"attempt {n} verdict is {v['outcome']}")
    for gate in (lambda: verdict_still_valid(d, run, baseline, v), lambda: planner_skip(baseline, packet, d),
                 lambda: unchanged_since(d, packet, dispatch["file_hashes"], "the Verifier was dispatched")):
        try:
            gate()
        except Refused as exc:
            errs.append(str(exc))
    sc = scope(d, packet, run.get("slice_frozen"))
    errs += sc["problems"]
    need_(not check_failures(check), f"command checks failed: {', '.join(check_failures(check))}")
    try:
        acknowledged(run, packet, report)
    except Refused as exc:
        errs.append(str(exc))
    errs += evidence_problems(d, run, packet, report, v)[0]
    errs += pin_problems(d, run)
    if run["settings"]["mutation_probe"]:
        # Prevents: tautological commands passing when the Owner opted into the full mutation probe (05-spec §4).
        mp = d / art("mutation", n)
        errs += mutation.problems(load(mp) if mp.is_file() else None, baseline, dispatch["file_hashes"])
    return errs


def _waived(run: dict) -> set:
    return {o["item"] for o in run.get("overrides", [])}


def acknowledged(run: dict, packet: dict, report: dict) -> None:
    # Prevents: an agent "forgetting" a chosen skill (delivery + acknowledgement; self-reported, never proof).
    unread = [s["id"] for s in packet.get("required_skills", []) if s.get("required")
              and s["id"] not in report.get("skills_read", []) and s["id"] not in _waived(run)]
    need(not unread, f"required skills not acknowledged in skills_read: {', '.join(unread)}")


def evidence_problems(d: Path, run: dict, packet: dict, report: dict, v: dict) -> tuple[list[str], list[str]]:
    """(blocking problems, gaps). Evidence keys gate only required skills; optional ones become gaps (03 §4 step 5)."""
    errs, gaps, root = [], [], root_of(d)
    have = {**report.get("evidence", {}), **v.get("evidence", {})}
    for s in packet.get("required_skills", []):
        if s["id"] in _waived(run):
            continue
        for key in s.get("evidence_keys", []):
            val = have.get(key)
            problem = None
            if val in (None, "", [], {}):
                problem = f"{s['id']}: evidence key {key!r} missing from the report and verdict"
            elif key.endswith(("_path", "_file")) and not _ref_exists(d, root, str(val)):
                problem = f"{s['id']}: evidence file {val!r} for {key!r} does not exist"
            if problem:
                # Prevents: a skill whose method needs an artifact (e.g. a screenshot) being silently skipped.
                (errs if s.get("required") else gaps).append(problem)
    if run["settings"].get("skill_verification") == "verifier":
        want = [s["id"] for s in packet.get("required_skills", []) if s.get("required") and s["id"] not in _waived(run)]
        got = {a.get("id"): a for a in v.get("skill_assessments", []) if isinstance(a, dict)}
        missing = [i for i in want if i not in got]
        if missing:
            errs.append(f"skill_verification is verifier: no skill_assessments entry for {', '.join(missing)}")
        errs += [f"Verifier judged {i} not followed" for i in want if got.get(i, {}).get("followed") == "no"]
    return errs, gaps


def history_problems(errs: list[str]) -> list[str]:
    return [e for e in errs if e.startswith(("head_moved", "index_changed"))]


def history_way_out(d: Path, then: str) -> str:
    """How to finish after a commit, a branch switch or staging during the run. cf never touches history itself, and names
    `git reset` only where it loses nothing: same branch, the start commit below HEAD, nothing staged at the start, no
    merge under way, and nothing staged that the files no longer hold."""
    root, snap = root_of(d), load(Path(d) / SNAPSHOT)
    hs, start = head_state(root), snap["head"]

    def names(*args):
        return set(git(root, "diff", "--name-only", "-z", *args).stdout.decode("utf-8", "replace").split("\0")) - {""}
    tree = git(root, "ls-tree", "-r", "-z", start).stdout.decode("utf-8", "replace").split("\0") if start else []
    at_start = sorted([x.split("\t", 1)[0].split()[0], x.split("\t", 1)[0].split()[2], x.split("\t", 1)[1]] for x in tree if x)
    listed = {w for p in (Path(d) / "lead").glob("PACKET-*.json") for w in load(p)["writes"]}
    others = [f for f in changes_since_start(root, snap) if f not in listed]
    why = ("the repository had no commit at the start" if not start else
           "the branch was switched" if hs["branch"] != snap["branch"] else
           "something was already staged at the start" if at_start != sorted([m, b, p] for m, b, _, p in snap["index_entries"]) else
           "the start commit is no longer part of this branch"
           if git(root, "merge-base", "--is-ancestor", start, "HEAD").returncode else
           "a merge, cherry-pick or revert is under way" if any(
               git(root, "rev-parse", "-q", "--verify", x).returncode == 0 for x in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"))
           else "a staged version differs from the file" if names() & names("--cached") else "")
    if why:
        return (f"; a retry can't fix this. The branch has to be back on {(snap['branch'] or 'the start').replace('refs/heads/', '')} at "
                f"{(start or 'no commit')[:12]} with only the start's entries staged, and cf can't name a safe way ({why}). Ask the Owner; "
                "otherwise `cf end <run> --outcome escalated` keeps the code in the files, unverified")
    back = f". When the run has ended, `git reset {hs['head']}` brings the commit back" if hs["head"] != start else ""
    return (f"; a retry can't fix this, but nothing is lost: with the Owner's yes run `git reset {start}` (it changes no file), then "
            + (f"have {_some(others, 200)} moved out of the repository (no packet lists it, so it would still block the run; it can come "
               "back when the run has ended), then " if others else "") + f"{then}{back}")


def pin_problems(d: Path, run: dict) -> list[str]:
    # Prevents: supply-chain drift of skill files during a run (opt-in strict_pins).
    if not run["settings"].get("strict_pins"):
        return []
    pins = load(Path(d) / SKILLS).get("pins", {})
    return [f"strict_pins: skill file changed since start: {p}" for p, h in pins.items() if file_sha(Path(p)) != h]


def verdict_still_valid(d: Path, run: dict, baseline: dict, v: dict) -> None:
    need(nonce_ok(v, load(Path(d) / art("dispatch", run["attempt"]))), "verdict nonce does not match")
    need(all(c["result"] == "pass" for c in v["criteria"]), "the verdict contains a failed criterion")
    meaningfulness(d, run, baseline, v)


def evidence_hashes(d: Path, evidence: dict) -> dict:
    """sha256 of every evidence value that names an existing file (repo or run folder), recorded at `end`."""
    root, out = root_of(d), {}
    for k, val in evidence.items():
        if isinstance(val, str) and k.endswith(("_path", "_file")):
            for base in (Path(d), root):
                p = base / val
                if p.is_file() and p.resolve().is_relative_to(base.resolve()):
                    out[k] = file_sha(p)
                    break
    return out


# ---- M7 sequential slices -------------------------------------------------------------------------------------

def slices_plan(baseline: dict, obj: dict) -> list[dict]:
    """Normalized slices from an accepted `cf3-slices-1`; checks only what cf can know (ids, order, criteria)."""
    ids, seen, out = {c["id"] for c in baseline["criteria"]}, set(), []
    for s in obj["slices"]:
        sid = s["slice_id"]
        need(sid not in seen and sid != "integration", f"slice id {sid!r} is repeated or reserved")
        # Prevents: a slice that depends on work scheduled after it (slices run strictly in order).
        late = [x for x in s.get("depends_on", []) if x not in seen]
        need(not late, f"slice {sid} depends on {', '.join(late)}, which is not an earlier slice")
        crit = s.get("criteria") or []
        # Prevents: a slice with nothing gated, or gated on criteria the Owner never pinned.
        need(crit and set(crit) <= ids, f"slice {sid} must name one or more pinned criteria ids ({', '.join(sorted(ids))})")
        seen.add(sid)
        out.append({"slice_id": sid, "goal": s["goal"], "writes": list(s["writes"]),
                    "depends_on": list(s.get("depends_on", [])), "criteria": list(crit)})
    return out


def active_slice(run: dict) -> dict | None:
    """The active slice; after the last one, the integration slice (every criterion, union of writes); None unsliced."""
    sl = run.get("slices")
    if not sl:
        return None
    if run["active_slice"] < len(sl):
        return sl[run["active_slice"]]
    return {"slice_id": "integration", "goal": "integrate all slices: every pinned criterion holds together",
            "writes": sorted({w for s in sl for w in s["writes"]}), "depends_on": [s["slice_id"] for s in sl],
            "criteria": None}


def criteria_view(run: dict, baseline: dict) -> dict:
    """The baseline as the active slice is gated: its own criteria only (same pinned sha256); unsliced = all."""
    s = active_slice(run)
    if not s or s["criteria"] is None:
        return baseline
    return dict(baseline, criteria=[c for c in baseline["criteria"] if c["id"] in s["criteria"]])


def slice_writes(run: dict, packet: dict) -> None:
    s = active_slice(run)
    if s:
        # Prevents: one slice's packet reaching into files planned for another slice.
        extra = sorted(set(packet["writes"]) - set(s["writes"]))
        need(not extra, f"packet writes {', '.join(extra)} outside slice {s['slice_id']} ({', '.join(s['writes'])})")


def changed_hashes(d: Path) -> dict:
    root = root_of(d)
    return {f: content_id(root, f) for f in changes_since_start(root, load(Path(d) / SNAPSHOT))}


def slice_attempt(run: dict) -> int:
    """Attempt number within the active slice; the attempt limit applies per slice."""
    return run["attempt"] - run.get("slice_base", 1) + 1
