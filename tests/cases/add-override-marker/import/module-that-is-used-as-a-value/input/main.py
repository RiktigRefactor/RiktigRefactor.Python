import prices


def describe(module):
    return [name for name in ("Price", "Rounded") if hasattr(module, name)]


assert describe(prices) == ["Price", "Rounded"]
assert prices.Rounded().total() == 2
