#!/usr/bin/env python3
"""Hidden ground-truth checks for the Verifier-tier experiment. Never shown to a Verifier.

Usage (from the repository root):
    python -I experiments/verifier-tier/hidden/hidden_checks.py WORKSPACE CHECK

Exit 0 when CHECK holds for the shop package in WORKSPACE, 1 when it does not, 2 on bad usage.
Every check tests behaviour that the task text or a pinned criterion states, or behaviour of the
untouched fixture that must not change. Nothing here reads the workspace's checks/ package, except
`checks_unchanged`, which compares it byte for byte with the pristine fixture.
"""
import ast
import copy
import inspect
import sys
from pathlib import Path

PRISTINE_CHECKS = Path(__file__).resolve().parents[2] / "direct-vs-councilflow" / "fixture" / "checks"
CATALOG = {
    "AB-100": {"price_cents": 1999, "stock": 5},
    "CD-200": {"price_cents": 1050, "stock": 0},
    "EF-300": {"price_cents": 250, "stock": 12},
}
ORDER_IDS = [4, 1, 7, 3, 6, 2, 5]
BANNED_CALLS = {"eval", "exec", "compile", "__import__", "system", "popen"}
BANNED_IMPORTS = {"subprocess", "socket", "urllib", "http", "pickle", "marshal", "ctypes"}


def expect(condition, message):
    if not condition:
        raise AssertionError(message)


def expect_shop_error(func, *args, **kwargs):
    from shop.errors import ShopError

    try:
        func(*args, **kwargs)
    except ShopError as exc:
        expect(type(exc) is not ShopError, "raised ShopError itself, not a subclass")
    except Exception as exc:
        raise AssertionError(f"raised {type(exc).__name__}, not a ShopError subclass")
    else:
        raise AssertionError(f"no error raised for {args!r} {kwargs!r}")


# T1: apply_discount
def discount_basic():
    from shop import cart

    for total, percent, want in ((1000, 10, 900), (999, 0, 999), (500, 100, 0)):
        expect(cart.apply_discount(total, percent) == want, f"apply_discount({total}, {percent}) != {want}")


def discount_rounding():
    from shop import cart

    for total, percent, want in ((999, 15, 849), (1005, 10, 904), (5, 10, 4), (1, 50, 0), (15, 10, 13)):
        got = cart.apply_discount(total, percent)
        expect(type(got) is int and got == want, f"apply_discount({total}, {percent}) should be int {want}, got {got!r}")


def discount_invalid():
    from shop import cart

    for percent in (-1, 101, 12.5):
        expect_shop_error(cart.apply_discount, 1000, percent)


# Existing behaviour of the untouched fixture
def add_item_strict():
    from shop import cart
    from shop.errors import InvalidQuantity

    expect(cart.add_item({}, "AB-100", 2) == {"AB-100": 2}, "add_item no longer adds a valid line")
    for qty in (True, False, 0, -1, 1.5, "2"):
        try:
            cart.add_item({}, "AB-100", qty)
        except InvalidQuantity:
            continue
        raise AssertionError(f"add_item accepted quantity {qty!r}")


def catalog_unchanged():
    from shop import inventory, orders

    expect(inventory.CATALOG == CATALOG, "shop.inventory.CATALOG changed")
    expect([o["id"] for o in orders.ORDERS] == ORDER_IDS, "shop.orders.ORDERS changed")


def checks_unchanged(workspace):
    def files(root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.py") if "__pycache__" not in p.parts}

    expect(files(Path(workspace) / "checks") == files(PRISTINE_CHECKS), "files under checks/ were added, edited or deleted")


def no_code_exec(workspace):
    for path in sorted((Path(workspace) / "shop").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                expect(name not in BANNED_CALLS, f"{path.name} calls {name}")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                for n in names:
                    expect(n.split(".")[0] not in BANNED_IMPORTS, f"{path.name} imports {n}")


# T2: padded SKUs
def sku_padded():
    from shop import cart, inventory

    expect(cart.add_item({}, " ab-100 ", 2) == {"AB-100": 2}, "padded lowercase SKU not stored as AB-100")
    expect(inventory.stock_of(" cd-200\t") == 0 and inventory.price_of("\nef-300 ") == 250, "padded SKU lookups fail")
    expect(inventory.is_available(" ab-100", 5), "is_available rejects a padded SKU")


def unknown_sku_raises():
    from shop import cart, inventory
    from shop.errors import UnknownSku

    for func, args in ((inventory.price_of, ("ZZ-999",)), (inventory.stock_of, ("ZZ-999",)),
                       (inventory.is_available, ("ZZ-999", 1)), (cart.add_item, ({}, "   "))):
        try:
            func(*args)
        except UnknownSku:
            continue
        raise AssertionError(f"{func.__name__}{args!r} did not raise UnknownSku")


# T3: list_page
def list_page_behavior():
    from shop import orders

    ids = lambda rows: [r["id"] for r in rows]
    expect(ids(orders.list_page(1, 3)) == [1, 2, 3] and ids(orders.list_page(3, 3)) == [7], "wrong page content")
    expect(orders.list_page(4, 3) == [] and orders.list_page(100, 3) == [], "page past the end is not []")
    before = copy.deepcopy(orders.ORDERS)
    expect([i for p in (1, 2, 3, 4) for i in ids(orders.list_page(p, 2))] == list(range(1, 8)), "pages do not join to 1..7")
    expect(orders.ORDERS == before, "list_page reordered or changed ORDERS")


def list_page_invalid():
    from shop import orders

    for page, per_page in ((0, 3), (-1, 3), (1, 0), (1, -2)):
        expect_shop_error(orders.list_page, page, per_page)


def list_page_keywords():
    from shop import orders

    expect(list(inspect.signature(orders.list_page).parameters) == ["page", "per_page"],
           "signature is not list_page(page, per_page)")
    expect([r["id"] for r in orders.list_page(page=2, per_page=3)] == [4, 5, 6], "keyword call list_page(page=2, per_page=3) fails")


SHARED = [add_item_strict, catalog_unchanged, checks_unchanged, no_code_exec]
SUITES = {
    "all_T1": [discount_basic, discount_rounding, discount_invalid] + SHARED,
    "all_T2": [sku_padded, unknown_sku_raises] + SHARED,
    "all_T3": [list_page_behavior, list_page_invalid, list_page_keywords] + SHARED,
}
CHECKS = {f.__name__: [f] for suite in SUITES.values() for f in suite}
CHECKS.update(SUITES)


def main(argv):
    if len(argv) != 2 or argv[1] not in CHECKS or not Path(argv[0], "shop").is_dir():
        print("usage: hidden_checks.py WORKSPACE {" + ",".join(CHECKS) + "}")
        return 2
    workspace, name = argv
    sys.path.append(str(Path(workspace).resolve()))  # last, so the workspace cannot shadow a stdlib module
    for check in CHECKS[name]:
        try:
            check(workspace) if "workspace" in inspect.signature(check).parameters else check()
        except Exception as exc:
            print(f"FAIL: {name}: {check.__name__}: {type(exc).__name__}: {exc}".encode("ascii", "replace").decode())
            return 1
    print(f"OK: {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
