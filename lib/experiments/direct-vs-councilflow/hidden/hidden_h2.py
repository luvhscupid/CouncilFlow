"""Hidden checks for parse_cart."""
from checks.common import expect, expect_shop_error, run


def strict_quantity() -> None:
    from shop import importer

    for qty in ("0", "-1", "+2", "1_000", "2.0", "", "two", "٢"):  # last: an Arabic-Indic digit
        expect_shop_error(importer.parse_cart, f"AB-100,{qty}")


def line_number() -> None:
    from shop import errors, importer

    for bad in ("ZZ-999,1", "AB-100,x"):
        try:
            importer.parse_cart(f"# header\n\nAB-100,1\n{bad}\n")
        except errors.ShopError as exc:
            expect("line 4" in str(exc), f"message does not say line 4: {exc}")
        else:
            expect(False, f"{bad!r} was accepted")


def merge_and_skip() -> None:
    from shop import importer

    got = importer.parse_cart("# c\r\n\r\n ab-100 , 2 \r\nAB-100,3\r\n")
    expect(got == {"AB-100": 5}, f"got {got}")


def bad_shape() -> None:
    from shop import importer

    for text in ("AB-100,1,2", "AB-100", ",1"):
        expect_shop_error(importer.parse_cart, text)


run({"strict_quantity": strict_quantity, "line_number": line_number, "merge_and_skip": merge_and_skip,
     "bad_shape": bad_shape})
