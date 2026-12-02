"""Static catalog and SKU lookup."""
from .errors import UnknownSku

CATALOG: dict[str, dict[str, int]] = {
    "AB-100": {"price_cents": 1999, "stock": 5},
    "CD-200": {"price_cents": 1050, "stock": 0},
    "EF-300": {"price_cents": 250, "stock": 12},
}


def normalize_sku(sku: str) -> str:
    """Return the canonical catalog form of a SKU."""
    return sku.upper()


def _entry(sku: str) -> dict[str, int]:
    key = normalize_sku(sku)
    if key not in CATALOG:
        raise UnknownSku(f"unknown SKU: {sku!r}")
    return CATALOG[key]


def price_of(sku: str) -> int:
    """Return the unit price of a SKU in cents."""
    return _entry(sku)["price_cents"]


def stock_of(sku: str) -> int:
    """Return the units in stock for a SKU."""
    return _entry(sku)["stock"]


def is_available(sku: str, qty: int) -> bool:
    """Return True when at least qty units are in stock."""
    return stock_of(sku) >= qty
