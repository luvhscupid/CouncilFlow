"""Build the CouncilFlow 3 release zip (dist/councilflow-<version>.zip + .sha256), deterministic.

Contents: src/install.py, src/councilflow/ (core), src/examples/, README.md, LICENSE. Published as a GitHub Release
asset (D12), never committed. The boundary check refuses private workspace or observer paths and local user paths.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SKIP = {"__pycache__", "tests"}
# Prevents: private records (O-track workspace, observer files) or a local user path shipping in the public release.
PRIVATE = re.compile(rb"CouncilFlow-Workspace|observer-records|[A-Za-z]:\\\\Users\\\\|/home/[a-z]|/Users/[A-Za-z]")


def version() -> str:
    text = (SRC / "councilflow/__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def package_files() -> dict[str, bytes]:
    files = {"install.py": (SRC / "install.py").read_bytes(), "README.md": (ROOT / "README.md").read_bytes(),
             "LICENSE": (ROOT / "LICENSE").read_bytes()}
    for top in ("councilflow", "examples"):
        for p in sorted((SRC / top).rglob("*")):
            rel = p.relative_to(SRC)
            if p.is_symlink():
                raise ValueError(f"link not allowed: {p}")
            if p.is_file() and not SKIP & set(rel.parts) and p.suffix not in (".pyc", ".pyo"):
                files[rel.as_posix()] = p.read_bytes()
    # every shipped file is text: LF everywhere, so a Windows checkout (autocrlf) builds the same bytes as Linux
    return {k: v.replace(b"\r\n", b"\n") for k, v in files.items()}


def boundary_problems(files: dict[str, bytes]) -> list[str]:
    return [name for name, data in files.items() if PRIVATE.search(name.encode()) or PRIVATE.search(data)]


def build(out_dir: Path | None = None) -> dict:
    files, v = package_files(), version()
    bad = boundary_problems(files)
    if bad:
        raise SystemExit(f"release boundary: private or local paths in {', '.join(bad)}")
    archive = (out_dir or ROOT / "dist") / f"councilflow-{v}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    prefix = f"councilflow-{v}/"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(prefix + name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
            z.writestr(info, files[name])
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii",
                                                           newline="\n")
    return {"archive": archive.as_posix(), "sha256": digest, "entries": len(files)}


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
