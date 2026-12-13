"""Cart operations on plain dicts mapping SKU to quantity."""
from .errors import InvalidQuantity
from .inventory import normalize_sku, price_of


def new_cart() -> dict[str, int]:
    """Return an empty cart."""
    return {}


def add_item(cart: dict[str, int], sku: str, qty: int = 1) -> dict[str, int]:
    """Return a copy of cart with qty units of sku added."""
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
        raise InvalidQuantity(f"quantity must be a positive integer: {qty!r}")
    key = normalize_sku(sku)
    price_of(key)
    updated = dict(cart)
    updated[key] = updated.get(key, 0) + qty
    return updated


def cart_total(cart: dict[str, int]) -> int:
    """Return the cart total in cents."""
    return sum(price_of(sku) * qty for sku, qty in cart.items())
