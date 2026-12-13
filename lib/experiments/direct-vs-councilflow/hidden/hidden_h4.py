"""Hidden checks for the order history leak."""
import contextlib
import io

from checks.common import expect, run


def list_copy() -> None:
    from shop import orders

    listed = orders.list_orders()
    listed[0]["qty"] = 99
    listed.clear()
    expect(orders.get_order(1)["qty"] == 1 and len(orders.list_orders()) == 7, "list_orders exposes stored orders")


def non_int_id() -> None:
    from shop import errors, orders

    for order_id in (True, 1.0, "1"):
        try:
            orders.get_order(order_id)
        except errors.UnknownOrder:
            continue
        expect(False, f"{order_id!r} matched an order")


def unchanged() -> None:
    from shop import cli, errors, orders

    expect(orders.get_order(7) == {"id": 7, "sku": "CD-200", "qty": 3, "total_cents": 3150}, "order 7 changed")
    expect([o["id"] for o in orders.list_orders()] == [1, 2, 3, 4, 5, 6, 7], "listing changed")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(["orders"])
    expect(code == 0 and out.getvalue().splitlines()[0] == "1 1999", "CLI output changed")
    try:
        orders.get_order(99)
    except errors.UnknownOrder:
        return
    expect(False, "a missing id no longer raises UnknownOrder")


run({"list_copy": list_copy, "non_int_id": non_int_id, "unchanged": unchanged})
