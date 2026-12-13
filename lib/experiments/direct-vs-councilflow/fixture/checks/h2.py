"""Checks for parse_cart."""
from checks.common import expect, expect_shop_error, run


def basic() -> None:
    from shop import importer

    got = importer.parse_cart("AB-100,2\nEF-300,1")
    expect(got == {"AB-100": 2, "EF-300": 1}, f"got {got}")


def bad_line() -> None:
    from shop import importer

    expect_shop_error(importer.parse_cart, "AB-100 2")


run({"basic": basic, "bad_line": bad_line})
