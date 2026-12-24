import prices

assert not hasattr(prices, "FEE")
assert prices.with_fee(1) == 12346
try:
    prices.FEE
    found = True
except AttributeError:
    found = False
assert not found
