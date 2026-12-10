"""Package the Claude Code plugin (plugins/councilflow) into dist/councilflow-claude-plugin.zip (+ .sha256), deterministic."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/councilflow"
SKIP = {"__pycache__"}
SKIP_SUFFIX = (".pyc", ".pyo")
FORBIDDEN = {".git", ".councilflow", ".env", "credentials.json", "token.json"}


def package_files() -> dict[str, bytes]:
    out = {}
    for path in sorted(PLUGIN.rglob("*"), key=lambda path: path.relative_to(PLUGIN).parts):
        if path.is_symlink():
            raise ValueError(f"link not allowed: {path}")
        rel = path.relative_to(PLUGIN).as_posix()
        if (not path.is_file() or SKIP & set(path.parts) or path.suffix in SKIP_SUFFIX
                or FORBIDDEN & set(path.parts)):
            continue
        out[rel] = path.read_bytes()
    return out


def build(output: Path | None = None) -> dict:
    files = package_files()
    archive = Path(output) if output is not None else ROOT / "dist/councilflow-claude-plugin.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(
        f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    return {"archive": archive.as_posix(), "sha256": digest, "entries": len(files)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("build",))
    parser.add_argument("--output", type=Path, help="write archive and sidecar to this path")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.output)))
    except ValueError as exc:
        print(exc); sys.exit(1)
