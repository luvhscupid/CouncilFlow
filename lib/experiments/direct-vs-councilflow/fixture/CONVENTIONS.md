# Shop conventions

- Money is integer cents. Never use floats for money.
- Errors raise subclasses of `shop.errors.ShopError`. Never raise a bare
  `ValueError`, `Exception` or other builtin error for a shop rule.
- Every public function has a type-hinted signature and a one-line docstring.
- New CLI commands are registered in the `COMMANDS` dict in `shop/cli.py`.
