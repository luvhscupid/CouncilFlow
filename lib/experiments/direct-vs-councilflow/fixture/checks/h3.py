"""Checks for split_cents."""
from checks.common import expect, expect_shop_error, run


def even() -> None:
    from shop import money

    expect(money.split_cents(100, [1, 1, 1]) == [34, 33, 33], "100 over three equal weights")
    expect(money.split_cents(10, [1, 1]) == [5, 5], "10 over two equal weights")


def negative() -> None:
    from shop import money

    expect_shop_error(money.split_cents, -1, [1])


run({"even": even, "negative": negative})
