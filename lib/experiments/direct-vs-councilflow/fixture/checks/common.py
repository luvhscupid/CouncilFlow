"""Shared helpers for criterion checks. Exit 0 when the case holds, 1 when it does not."""
import sys


def expect(condition: bool, message: str) -> None:
    """Fail the case with message unless condition holds."""
    if not condition:
        raise AssertionError(message)


def expect_shop_error(func, *args) -> None:
    """Fail unless func(*args) raises a proper subclass of ShopError."""
    from shop.errors import ShopError

    try:
        func(*args)
    except ShopError as exc:
        expect(type(exc) is not ShopError, "raised ShopError itself, not a subclass")
    except Exception as exc:
        raise AssertionError(f"raised {type(exc).__name__}, not a ShopError subclass")
    else:
        raise AssertionError(f"no error raised for arguments {args!r}")


def run(cases: dict) -> None:
    """Run the case named by argv[1]; print one ASCII line and exit."""
    if len(sys.argv) != 2 or sys.argv[1] not in cases:
        print("usage: case is one of " + ", ".join(cases))
        sys.exit(2)
    name = sys.argv[1]
    try:
        cases[name]()
    except AssertionError as exc:
        print("FAIL: " + name + ": " + str(exc).encode("ascii", "replace").decode())
        sys.exit(1)
    except Exception as exc:
        text = f"{type(exc).__name__}: {exc}".encode("ascii", "replace").decode()
        print("FAIL: " + name + ": " + text)
        sys.exit(1)
    print("OK: " + name)
