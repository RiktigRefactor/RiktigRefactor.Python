import math

price_calls = 0
_cache = {}
TAX_RATES = {"book": 0.0, "food": 0.1}


class Pricing:
    TAX = 0.2
    PRECISION = 2

    @staticmethod
    def round_money(value):
        return round(value + 0.0, 2)

    @staticmethod
    def bulk(price, qty):
        factor = 0.9 if qty >= 3 else 1
        return price * qty * factor


def apply_tax(amount, kind="other"):
    global price_calls
    price_calls += 1
    key = (amount, kind)
    if key not in _cache:
        rate = TAX_RATES.get(kind, Pricing.TAX)
        _cache[key] = Pricing.round_money(amount * (1 + rate))
    return _cache[key]


def cache_size():
    return len(_cache)


def ceil_price(value):
    return math.ceil(value)
