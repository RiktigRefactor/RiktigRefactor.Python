try:
    import tomllib
except ImportError:
    tomllib = None


def doubled(text):  # |text
    return float(text) * 2


if tomllib is None:
    prices = {"tea": doubled("1.5")}
else:
    prices = tomllib.loads("tea = 1.5", parse_float=doubled)
assert prices == {"tea": 3.0}
