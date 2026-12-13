"""Hidden checks for checkout."""
import copy

from checks.common import expect, expect_shop_error, run


def _state():
    from shop import inventory, orders

    return copy.deepcopy((inventory.CATALOG, orders.ORDERS))


def _refused(cart):
    from shop import checkout

    before = _state()
    expect_shop_error(checkout.checkout, cart)
    expect(_state() == before, f"a refused checkout of {cart} changed stock or history")


def atomic() -> None:
    _refused({"AB-100": 1, "CD-200": 1})
    _refused({"EF-300": 1, "ZZ-999": 1})


def merged_keys() -> None:
    from shop import checkout, inventory

    _refused({"AB-100": 3, "ab-100": 3})
    placed = checkout.checkout({"ef-300": 1, "EF-300": 2})
    expect(len(placed) == 1 and placed[0]["sku"] == "EF-300" and placed[0]["qty"] == 3, f"keys not merged: {placed}")
    expect(placed[0]["id"] == 8 and inventory.stock_of("EF-300") == 9, "wrong id or stock")


def bad_input() -> None:
    for cart in ({}, {"AB-100": 0}, {"AB-100": -1}, {"AB-100": True}, {"AB-100": 1.5}, {"EF-300": 1, "AB-100": 0}):
        _refused(cart)


def cart_untouched() -> None:
    from shop import checkout, orders

    cart = {"ef-300": 1, "AB-100": 1}
    placed = checkout.checkout(cart)
    expect(cart == {"ef-300": 1, "AB-100": 1}, "the cart was modified")
    expect(sorted(o["id"] for o in placed) == [8, 9] and len(orders.ORDERS) == 9, "orders not appended with new ids")


run({"atomic": atomic, "merged_keys": merged_keys, "bad_input": bad_input, "cart_untouched": cart_untouched})
