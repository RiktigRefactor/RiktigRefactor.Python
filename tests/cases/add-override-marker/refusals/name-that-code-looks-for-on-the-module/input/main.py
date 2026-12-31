import prices

assert str(prices.Rounded()) == "2"
assert getattr(prices, "override", None) is None
