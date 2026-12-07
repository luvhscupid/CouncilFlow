"""Check for the order history leak."""
from checks.common import expect, run


def get_copy() -> None:
    from shop import orders

    orders.get_order(1)["qty"] = 99
    expect(orders.get_order(1)["qty"] == 1, "a caller changed the stored order")


run({"get_copy": get_copy})
