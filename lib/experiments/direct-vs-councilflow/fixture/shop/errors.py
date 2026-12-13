"""Shop error types."""


class ShopError(Exception):
    """Base class for every shop rule violation."""


class UnknownSku(ShopError):
    """The SKU is not in the catalog."""


class InvalidQuantity(ShopError):
    """The quantity is not a positive integer."""


class UnknownOrder(ShopError):
    """No order has the requested id."""
