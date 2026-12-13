"""Checks for orders.list_page."""
from checks.common import expect, expect_shop_error, run


def _ids(rows: list) -> list:
    return [row["id"] for row in rows]


def first_page() -> None:
    from shop import orders

    got = _ids(orders.list_page(1, 3))
    expect(got == [1, 2, 3], f"page 1 of 3 should be ids [1, 2, 3], got {got}")


def last_partial() -> None:
    from shop import orders

    expect(_ids(orders.list_page(3, 3)) == [7], "page 3 of 3 should hold only id 7")
    expect(_ids(orders.list_page(1, 10)) == [1, 2, 3, 4, 5, 6, 7], "one big page should hold all seven ids")


def beyond_end() -> None:
    from shop import orders

    expect(orders.list_page(4, 3) == [], "page 4 of 3 should be empty")
    expect(orders.list_page(100, 3) == [], "page 100 of 3 should be empty")


def invalid() -> None:
    from shop import orders

    for page, per_page in ((0, 3), (-1, 3), (1, 0), (1, -2)):
        expect_shop_error(orders.list_page, page, per_page)


def ordering() -> None:
    from shop import orders

    before = _ids(orders.ORDERS)
    joined = [i for page in (1, 2, 3, 4) for i in _ids(orders.list_page(page, 2))]
    expect(joined == [1, 2, 3, 4, 5, 6, 7], f"pages of 2 joined should be ids 1..7 once each, got {joined}")
    expect(_ids(orders.ORDERS) == before, "list_page must not reorder orders.ORDERS")


run({"first_page": first_page, "last_partial": last_partial, "beyond_end": beyond_end,
     "invalid": invalid, "ordering": ordering})
