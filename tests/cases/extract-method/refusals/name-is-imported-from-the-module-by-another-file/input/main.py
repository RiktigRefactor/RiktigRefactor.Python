try:
    from pricing import doubled
except ImportError:
    doubled = None

from pricing import price

assert price(4) == 9
assert doubled is None
