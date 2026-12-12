import importlib

prices = importlib.import_module("prices")

assert prices.price(4) == 9
assert [name for name in getattr(prices, "__dict__") if not name.startswith("__")] == ["price"]
