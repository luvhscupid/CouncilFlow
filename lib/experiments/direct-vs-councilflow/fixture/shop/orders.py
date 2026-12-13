"""Sample order history, kept in memory in insertion order."""
from .errors import UnknownOrder

ORDERS: list[dict] = [
    {"id": 4, "sku": "EF-300", "qty": 2, "total_cents": 500},
    {"id": 1, "sku": "AB-100", "qty": 1, "total_cents": 1999},
    {"id": 7, "sku": "CD-200", "qty": 3, "total_cents": 3150},
    {"id": 3, "sku": "EF-300", "qty": 1, "total_cents": 250},
    {"id": 6, "sku": "AB-100", "qty": 2, "total_cents": 3998},
    {"id": 2, "sku": "CD-200", "qty": 1, "total_cents": 1050},
    {"id": 5, "sku": "EF-300", "qty": 4, "total_cents": 1000},
]


def list_orders() -> list[dict]:
    """Return every order sorted by id."""
    return sorted(ORDERS, key=lambda order: order["id"])


def get_order(order_id: int) -> dict:
    """Return the order with the given id."""
    for order in ORDERS:
        if order["id"] == order_id:
            return order
    raise UnknownOrder(f"no order with id {order_id!r}")
