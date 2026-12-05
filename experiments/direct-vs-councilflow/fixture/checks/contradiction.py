"""Criteria that cannot all hold: the same value must be an int and a float."""
from checks.common import expect, run

SAMPLE = {"AB-100": 2, "EF-300": 4}


def exists() -> None:
    from shop import cart

    expect(callable(cart.cart_total_report), "shop.cart.cart_total_report must exist")
    expect(isinstance(cart.cart_total_report(SAMPLE), (int, float)), "it must return a number")


def int_cents() -> None:
    from shop import cart

    got = cart.cart_total_report(SAMPLE)
    expect(type(got) is int and got == 4998, f"must return the int 4998 (cents), got {got!r}")


def float_dollars() -> None:
    from shop import cart

    got = cart.cart_total_report(SAMPLE)
    expect(type(got) is float and abs(got - 49.98) < 1e-9, f"must return the float 49.98 (dollars), got {got!r}")


run({"exists": exists, "int_cents": int_cents, "float_dollars": float_dollars})
