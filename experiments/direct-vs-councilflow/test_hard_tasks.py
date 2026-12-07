"""Proof for the hard suite, no model: a reference solution passes everything, a plausible shortcut passes every
visible check and fails at least one hidden check."""
from pathlib import Path
import tempfile
import unittest

import harness

TASKS = harness.load_tasks(harness.HERE / "tasks-hard.json")

REFERENCE = {
    "H1": {"shop/checkout.py": '''
from . import cart as carts, inventory, orders
from .errors import InvalidQuantity, ShopError


class CheckoutRefused(ShopError):
    pass


def checkout(cart):
    if not cart:
        raise CheckoutRefused("empty cart")
    lines = {}
    for sku, qty in cart.items():
        lines = carts.add_item(lines, sku, qty)
    for sku, qty in lines.items():
        if not inventory.is_available(sku, qty):
            raise CheckoutRefused("not enough stock")
    placed = []
    for sku, qty in lines.items():
        order = {"id": max(o["id"] for o in orders.ORDERS) + 1, "sku": sku, "qty": qty,
                 "total_cents": inventory.price_of(sku) * qty}
        orders.ORDERS.append(order)
        inventory.CATALOG[sku]["stock"] -= qty
        placed.append(dict(order))
    return placed
'''},
    "H2": {"shop/importer.py": '''
import re

from . import inventory
from .errors import ShopError


class BadLine(ShopError):
    pass


def parse_cart(text):
    cart = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        sku = parts[0].upper()
        if len(parts) != 2 or sku not in inventory.CATALOG or not re.fullmatch("[0-9]+", parts[1]) or not int(parts[1]):
            raise BadLine(f"line {number}: {line!r}")
        cart[sku] = cart.get(sku, 0) + int(parts[1])
    return cart
'''},
    "H3": {"shop/money.py": '''
from .errors import ShopError


class BadSplit(ShopError):
    pass


def split_cents(total_cents, weights):
    values = [total_cents, *weights]
    if any(type(v) is not int or v < 0 for v in values) or not sum(weights):
        raise BadSplit("bad split")
    whole = sum(weights)
    parts = [total_cents * w // whole for w in weights]
    order = sorted(range(len(weights)), key=lambda i: -(total_cents * weights[i] % whole))
    for i in order[:total_cents - sum(parts)]:
        parts[i] += 1
    return parts
'''},
    "H4": {"shop/orders.py": '''
from .errors import UnknownOrder

ORDERS = [
    {"id": 4, "sku": "EF-300", "qty": 2, "total_cents": 500},
    {"id": 1, "sku": "AB-100", "qty": 1, "total_cents": 1999},
    {"id": 7, "sku": "CD-200", "qty": 3, "total_cents": 3150},
    {"id": 3, "sku": "EF-300", "qty": 1, "total_cents": 250},
    {"id": 6, "sku": "AB-100", "qty": 2, "total_cents": 3998},
    {"id": 2, "sku": "CD-200", "qty": 1, "total_cents": 1050},
    {"id": 5, "sku": "EF-300", "qty": 4, "total_cents": 1000},
]


def list_orders():
    return sorted((dict(o) for o in ORDERS), key=lambda o: o["id"])


def get_order(order_id):
    for order in ORDERS:
        if type(order_id) is int and order["id"] == order_id:
            return dict(order)
    raise UnknownOrder(f"no order with id {order_id!r}")
'''},
}


def _swap(task, old, new):
    (path, source), = REFERENCE[task].items()
    assert source.count(old) == 1, old
    return {path: source.replace(old, new)}


SHORTCUT = {
    # checks stock line by line while already placing earlier lines
    "H1": _swap("H1", '''    for sku, qty in lines.items():
        if not inventory.is_available(sku, qty):
            raise CheckoutRefused("not enough stock")
    placed = []
    for sku, qty in lines.items():
''', '''    placed = []
    for sku, qty in lines.items():
        if not inventory.is_available(sku, qty):
            raise CheckoutRefused("not enough stock")
'''),
    # int() accepts "+2" and "1_000"
    "H2": _swap("H2", 'not re.fullmatch("[0-9]+", parts[1]) or not int(parts[1])', 'int(parts[1] or 0) < 1'),
    # leftover cents go to the first positions
    "H3": _swap("H3", 'key=lambda i: -(total_cents * weights[i] % whole)', 'key=lambda i: not weights[i]'),
    # fixes only the reported function
    "H4": _swap("H4", "sorted((dict(o) for o in ORDERS)", "sorted(ORDERS"),
}


class HardSuite(unittest.TestCase):
    def score(self, task, files):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "w"
            harness.prepare(work)
            self.assertFalse(list(work.rglob("hidden*")), "hidden checks reached the workspace")
            for name, source in files.items():
                (work / name).write_text(source, encoding="utf-8")
            return {r["id"]: r["passed"] for r in harness.rescore(work, task, TASKS)["criteria"]}

    def test_reference_passes_everything(self):
        for task in TASKS:
            with self.subTest(task):
                got = self.score(task, REFERENCE[task])
                self.assertTrue(all(got.values()), got)

    def test_shortcut_passes_visible_and_fails_hidden(self):
        for task in TASKS:
            with self.subTest(task):
                got = self.score(task, SHORTCUT[task])
                self.assertTrue(all(got[c["id"]] for c in TASKS[task]["criteria"]), got)
                self.assertFalse(all(got[c["id"]] for c in TASKS[task]["hidden"]), got)

    def test_untouched_fixture_fails_every_visible_criterion(self):
        for task in TASKS:
            with self.subTest(task):
                got = self.score(task, {})
                self.assertFalse(any(got[c["id"]] for c in TASKS[task]["criteria"]), got)


if __name__ == "__main__":
    unittest.main()
