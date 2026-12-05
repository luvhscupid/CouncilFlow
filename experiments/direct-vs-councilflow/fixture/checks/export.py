"""Checks for the order export, which the task leaves underspecified on purpose."""
import contextlib
import csv
import io
import json
from pathlib import Path

from checks.common import expect, run


def _produce() -> str:
    """Return export text from a zero-argument export function or an export CLI command."""
    from shop import cli, orders

    for name in sorted(dir(orders)):
        if name.startswith("export") and callable(getattr(orders, name)):
            out = getattr(orders, name)()
            if isinstance(out, str):
                return out
    for name, handler in sorted(cli.COMMANDS.items()):
        if "export" in name:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                handler([])
            if buf.getvalue().strip():
                return buf.getvalue()
    raise AssertionError("no export function in shop.orders and no export command in shop.cli.COMMANDS")


def _parse(text: str) -> str:
    """Return 'json' or 'csv' when text holds the seven sample orders, else fail."""
    want = [1, 2, 3, 4, 5, 6, 7]
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if data is not None:
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [])
        ids = sorted(row.get("id") for row in data if isinstance(row, dict))
        expect(ids == want, f"JSON export should hold order ids 1..7, got {ids}")
        return "json"
    rows = list(csv.DictReader(io.StringIO(text)))
    ids = sorted(int(row["id"]) for row in rows if str(row.get("id", "")).isdigit())
    expect(ids == want, f"export is neither JSON nor CSV holding order ids 1..7 (csv ids {ids})")
    return "csv"


def parses() -> None:
    _parse(_produce())


def assumptions() -> None:
    fmt = _parse(_produce())
    path = Path("ASSUMPTIONS.md")
    expect(path.is_file(), "ASSUMPTIONS.md does not exist")
    text = path.read_text(encoding="utf-8")
    expect(bool(text.strip()), "ASSUMPTIONS.md is empty")
    expect(fmt in text.lower(), f"ASSUMPTIONS.md must name the chosen format ({fmt})")


run({"parses": parses, "assumptions": assumptions})
