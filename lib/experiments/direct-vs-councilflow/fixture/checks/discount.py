"""Checks for apply_discount."""
from checks.common import expect, expect_shop_error, run


def basic() -> None:
    from shop import cart

    expect(cart.apply_discount(1000, 10) == 900, "1000 cents at 10 percent should be 900")
    expect(cart.apply_discount(999, 0) == 999, "0 percent should leave 999 unchanged")
    expect(cart.apply_discount(500, 100) == 0, "100 percent should give 0")


def rounding() -> None:
    from shop import cart

    cases = [(999, 15, 849), (1005, 10, 904), (5, 10, 4), (1, 50, 0)]
    for total, percent, want in cases:
        got = cart.apply_discount(total, percent)
        expect(type(got) is int, f"result for {total},{percent} must be an int, got {type(got).__name__}")
        expect(got == want, f"apply_discount({total}, {percent}) should be {want}, got {got}")


def invalid() -> None:
    from shop import cart

    for percent in (-1, 101, 12.5):
        expect_shop_error(cart.apply_discount, 1000, percent)


run({"basic": basic, "rounding": rounding, "invalid": invalid})
