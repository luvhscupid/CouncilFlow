"""Checks for checkout."""
from checks.common import expect, expect_shop_error, run


def success() -> None:
    from shop import checkout, inventory

    placed = checkout.checkout({"AB-100": 2})
    expect(len(placed) == 1 and placed[0]["qty"] == 2 and placed[0]["total_cents"] == 3998, f"wrong orders: {placed}")
    expect(inventory.stock_of("AB-100") == 3, "stock was not reduced to 3")


def short_stock() -> None:
    from shop import checkout

    expect_shop_error(checkout.checkout, {"CD-200": 1})


run({"success": success, "short_stock": short_stock})
