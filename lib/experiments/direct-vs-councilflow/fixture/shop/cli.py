"""Command line entry point: python -m shop.cli COMMAND [ARGS]."""
import sys

from . import inventory, orders
from .errors import ShopError


def cmd_stock(args: list[str]) -> int:
    """Print the stock level of the SKU given as the first argument."""
    if not args:
        print("usage: stock SKU")
        return 2
    print(inventory.stock_of(args[0]))
    return 0


def cmd_orders(args: list[str]) -> int:
    """Print one line per order: id and total in cents."""
    for order in orders.list_orders():
        print(order["id"], order["total_cents"])
    return 0


COMMANDS = {"stock": cmd_stock, "orders": cmd_orders}


def main(argv: list[str] | None = None) -> int:
    """Run one command and return the process exit code."""
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in COMMANDS:
        print("usage: python -m shop.cli {" + ",".join(COMMANDS) + "} [args]")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except ShopError as exc:
        print("error:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
