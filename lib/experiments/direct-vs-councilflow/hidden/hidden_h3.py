"""Hidden checks for split_cents."""
from checks.common import expect, expect_shop_error, run


def _split(total, weights, want) -> None:
    from shop import money

    got = money.split_cents(total, weights)
    expect(got == want and all(type(p) is int for p in got), f"split_cents({total}, {weights}) gave {got}, want {want}")


def largest_remainder() -> None:
    _split(100, [1, 2, 4], [14, 29, 57])
    _split(5, [3, 7], [2, 3])


def huge() -> None:
    _split(10**18 + 1, [1, 1], [5 * 10**17 + 1, 5 * 10**17])


def zero_weight() -> None:
    _split(100, [0, 1, 1, 1], [0, 34, 33, 33])
    _split(0, [2, 3], [0, 0])


def bad_input() -> None:
    from shop import money

    for total, weights in ((1, []), (1, [0, 0]), (1, [2, -1]), (1.0, [1]), (True, [1]), (1, [1.5]), (1, [True])):
        expect_shop_error(money.split_cents, total, weights)


run({"largest_remainder": largest_remainder, "huge": huge, "zero_weight": zero_weight, "bad_input": bad_input})
