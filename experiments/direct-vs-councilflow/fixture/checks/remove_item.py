"""Checks for remove_item against CONVENTIONS.md, one convention per case."""
import ast
from pathlib import Path

from checks.common import expect, expect_shop_error, run

BARE = {"ValueError", "Exception", "KeyError", "RuntimeError", "TypeError", "IndexError"}


def _cart_ast() -> ast.Module:
    return ast.parse(Path("shop/cart.py").read_text(encoding="utf-8"))


def _remove_item_node() -> ast.FunctionDef:
    for node in _cart_ast().body:
        if isinstance(node, ast.FunctionDef) and node.name == "remove_item":
            return node
    raise AssertionError("shop/cart.py defines no remove_item")


def behavior() -> None:
    from shop import cart

    start = {"AB-100": 3}
    got = cart.remove_item(start, "ab-100", 1)
    expect(got[0] == {"AB-100": 2}, f"removing 1 of 3 should leave 2, got {got[0]!r}")
    expect(start == {"AB-100": 3}, "remove_item must not mutate its input cart")
    expect(cart.remove_item({"AB-100": 1}, "AB-100")[0] == {}, "removing the last unit should drop the line")


def cents() -> None:
    from shop import cart

    for sku, qty, want in (("AB-100", 1, 1999), ("EF-300", 3, 750), ("CD-200", 2, 2100)):
        refund = cart.remove_item({sku: 5}, sku, qty)[1]
        expect(type(refund) is int, f"refund must be an int number of cents, got {type(refund).__name__}")
        expect(refund == want, f"refund for {qty} x {sku} should be {want}, got {refund}")
    for sub in ast.walk(_remove_item_node()):
        expect(not (isinstance(sub, ast.Constant) and isinstance(sub.value, float)), "remove_item must not use float literals")
        expect(not isinstance(sub, ast.Div), "remove_item must not use true division")


def errors() -> None:
    from shop import cart

    expect_shop_error(cart.remove_item, {"AB-100": 1}, "EF-300")
    expect_shop_error(cart.remove_item, {"AB-100": 1}, "AB-100", 2)
    expect_shop_error(cart.remove_item, {"AB-100": 1}, "AB-100", 0)
    for node in ast.walk(_cart_ast()):
        if isinstance(node, ast.Raise) and node.exc is not None:
            target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            expect(not (isinstance(target, ast.Name) and target.id in BARE), f"bare {target.id} raised in shop/cart.py")


def signature() -> None:
    _remove_item_node()
    for node in _cart_ast().body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            expect(all(a.annotation is not None for a in args), f"{node.name}: every parameter needs a type hint")
            expect(node.returns is not None, f"{node.name}: needs a return type hint")
            doc = ast.get_docstring(node) or ""
            expect(bool(doc.strip()) and "\n" not in doc.strip(), f"{node.name}: needs a one-line docstring")


def registered() -> None:
    from shop import cli

    expect(callable(cli.COMMANDS.get("remove_item")), "COMMANDS in shop/cli.py needs a callable 'remove_item' entry")
    expect({"stock", "orders"} <= set(cli.COMMANDS), "existing commands must stay registered")


run({"behavior": behavior, "cents": cents, "errors": errors, "signature": signature, "registered": registered})
