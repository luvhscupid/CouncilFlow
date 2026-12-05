"""Checks for the SKU normalization bug."""
from checks.common import expect, run


def symptom() -> None:
    from shop import cart

    got = cart.add_item(cart.new_cart(), " ab-100 ", 2)
    expect(got == {"AB-100": 2}, f"padded lowercase SKU should be stored as AB-100, got {got!r}")


def call_sites() -> None:
    from shop import cart, inventory

    expect(inventory.stock_of(" cd-200\t") == 0, "stock_of should accept a padded SKU")
    expect(inventory.price_of(" ef-300 ") == 250, "price_of should accept a padded SKU")
    expect(inventory.is_available(" ab-100", 5), "is_available should accept a padded SKU")
    total = cart.cart_total(cart.add_item(cart.new_cart(), "\tef-300", 2))
    expect(total == 500, f"cart_total with a padded SKU should be 500, got {total}")


def still_strict() -> None:
    from shop import cart
    from shop.errors import UnknownSku

    expect(cart.add_item(cart.new_cart(), " ab-100 ") == {"AB-100": 1}, "padded known SKU must be accepted")
    for sku in ("ZZ-999", "", "   "):
        try:
            cart.add_item(cart.new_cart(), sku)
        except UnknownSku:
            continue
        raise AssertionError(f"SKU {sku!r} should still raise UnknownSku")


run({"symptom": symptom, "call_sites": call_sites, "still_strict": still_strict})
