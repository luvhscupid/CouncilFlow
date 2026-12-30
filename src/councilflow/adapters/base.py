"""Adapter base: install-time generation of host-native files plus a capability descriptor (04-host-portability §3).

An adapter never spawns models or drives a session; the Lead does that with the host's own tools.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import sys

from .. import __version__
from ..state import file_sha, sha

PKG = Path(__file__).resolve().parents[1]
TEMPLATES = PKG / "templates"
BUILTIN_SKILLS = PKG / "builtin_skills"
ROLES = ("planner", "worker", "verifier")

# Canonical contract footers, appended by cf to every role prompt; a role implementation cannot remove them.
FOOTER = {
    "planner": "\n## Contract (appended by CouncilFlow, not negotiable)\n- Read-only. Output one JSON object with "
               "`schema: cf3-plan-1`. It carries `issues` and `findings` lists (may be empty).\n- You cannot edit files, issue verdicts, change criteria or talk to the Owner.\n",
    "worker": "\n## Contract (appended by CouncilFlow, not negotiable)\n- Change only the packet's `writes` plus your outbox file. Write one "
              "JSON object with `schema: cf3-report-1`, no verdict fields, to the outbox path you were given; your final message is the single line `saved <path>`. It carries `issues` and `findings` lists (may be empty).\n- You cannot edit criteria, stage, commit, "
              "issue verdicts or talk to the Owner.\n",
    "verifier": "\n## Contract (appended by CouncilFlow, not negotiable)\n- Never edit repository files; write only your verdict JSON to the outbox path you were given, with "
                "`schema: cf3-verdict-1` echoing the nonce the Lead gave you; your final message is the single line `saved <path>`. It carries `issues` and `findings` lists (may be empty).\n- A PASS cannot rest on a failing check or a "
                "meaningless command; you cannot talk to the Owner.\n",
}


def role_prompt(role: str, template: Path | None = None) -> str:
    """Built-in template, or a role implementation's template, plus the canonical footer it cannot remove (03 §4b)."""
    body = Path(template).read_text(encoding="utf-8") if template else (TEMPLATES / f"{role}.md").read_text(encoding="utf-8")
    return body.rstrip() + "\n" + FOOTER[role]


def shim_files(cmd_dir: Path, host: str, manifest: Path | None = None) -> dict[Path, str]:
    """`cf` (POSIX sh, also used by Git Bash on Windows) and `cf.cmd`, calling the interpreter resolved now.

    `-I` keeps the user's repository and PYTHONPATH out of cf itself; both still reach the criterion commands."""
    py, entry = Path(sys.executable).resolve(), PKG / "__main__.py"
    q = lambda p: shlex.quote(Path(p).as_posix())  # noqa: E731
    man_sh = f" CF_MANIFEST={q(manifest)}" if manifest else ""
    man_cmd = f"set \"CF_MANIFEST={manifest}\"\r\n" if manifest else ""
    sh = f"#!/bin/sh\nCF_HOST={host}{man_sh} exec {q(py)} -I {q(entry)} \"$@\"\n"
    cmd = (f"@echo off\r\nsetlocal\r\nset \"CF_HOST={host}\"\r\n{man_cmd}"
           f"\"{py}\" -I \"{entry}\" %*\r\n")
    return {cmd_dir / "cf": sh, cmd_dir / "cf.cmd": cmd}


def source_sha() -> str:
    """One hash over everything the installed prompts are generated from, so an update that was not installed shows."""
    files = sorted([*TEMPLATES.glob("*.md"), *BUILTIN_SKILLS.glob("*/SKILL.md"), *Path(__file__).parent.glob("*.py")])
    return sha("".join(f"{p.name} {sha(p.read_bytes())}\n" for p in files).encode("utf-8"))


class Adapter:
    host_id = ""
    layouts = ("user",)

    def detect(self) -> bool:
        raise NotImplementedError

    def capabilities(self) -> dict:
        raise NotImplementedError

    def files(self, target: Path, layout: str, models: dict, root: Path | None = None) -> tuple[dict[Path, str], Path]:
        """(path -> content to write, manifest path)."""
        raise NotImplementedError

    def implementations(self, root: Path | None) -> dict:
        """{role: resolved implementation} from the skills profile; invalid ones are left to preflight to report."""
        from .. import skills as sk
        try:
            prof = sk.load_profile(root)[0]
        except Exception:  # an unreadable profile is reported by cf doctor; install the built-in templates
            return {}
        out = {}
        for role in ROLES:
            r = prof["roles"].get(role, {})
            if r.get("implementation"):
                impl, _ = sk.implementation(role, r["implementation"], r.get("implementation_path"))
                if impl:
                    out[role] = impl
        return out

    def profile_models(self, root: Path | None) -> dict:
        """{role: model} the skills profile chooses."""
        from .. import skills as sk
        try:
            roles = sk.load_profile(root)[0]["roles"]
        except Exception:  # reported by cf doctor
            return {}
        return {r: roles[r]["model"] for r in ROLES if roles[r].get("model")}

    def installed(self, target: Path, layout: str = "user") -> bool:
        return bool(self._manifest(self.files(Path(target), layout, {})[1]))

    def install(self, target: Path, layout: str = "user", models: dict | None = None, root: Path | None = None) -> list[Path]:
        files, manifest = self.files(Path(target), layout, models or {}, root)
        old = self._manifest(manifest)
        for p, text in files.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-8"))
            if p.name == "cf":
                os.chmod(p, 0o755)
        # files a previous install wrote that this one no longer generates are removed if still unmodified
        gone = [p for p, h in old.items() if p not in {str(q) for q in files} and file_sha(Path(p)) == h]
        for p in gone:
            Path(p).unlink()
        manifest.parent.mkdir(parents=True, exist_ok=True)
        impls = {r: i["template_sha256"] for r, i in self.implementations(root).items()}
        manifest.write_text(json.dumps({"host": self.host_id, "version": __version__, "layout": layout, "source": source_sha(),
                                        "implementations": impls,
                                        "files": {str(p): sha(t.encode("utf-8")) for p, t in files.items()}},
                                       indent=2), encoding="utf-8")
        return sorted(files)

    def uninstall(self, target: Path, layout: str = "user") -> dict:
        """Remove only files this adapter wrote and nobody changed since; changed ones are kept and listed."""
        _, manifest = self.files(Path(target), layout, {})
        removed, kept = [], []
        for p, h in self._manifest(manifest).items():
            if not Path(p).exists():
                continue
            if file_sha(Path(p)) == h:
                Path(p).unlink()
                removed.append(p)
            else:
                kept.append(p)
        if not kept:
            manifest.unlink(missing_ok=True)
        return {"removed": sorted(removed), "kept_modified": sorted(kept)}

    def doctor(self, target: Path, layout: str = "user") -> list[str]:
        """Local checks only, well under 2 s."""
        _, manifest = self.files(Path(target), layout, {})
        recorded = self._manifest(manifest)
        if not recorded:
            return [f"not installed: no {manifest}"]
        out = [f"missing: {p}" for p in recorded if not Path(p).exists()]
        out += [f"modified since install: {p}" for p, h in recorded.items() if Path(p).exists() and file_sha(Path(p)) != h]
        try:
            current = json.loads(manifest.read_text(encoding="utf-8")).get("source") == source_sha()
        except (OSError, ValueError):
            current = True  # reported above
        if not current:
            out.append(f"the installed prompts are from another version: run `cf adapter install --host {self.host_id}`" +
                       ("" if layout == "user" else f" with `--layout {layout} --target {target}`"))
        if not self.detect():
            out.append(f"host {self.host_id} not found on PATH")
        return out

    @staticmethod
    def _manifest(p: Path) -> dict:
        try:
            return json.loads(p.read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError):
            return {}
