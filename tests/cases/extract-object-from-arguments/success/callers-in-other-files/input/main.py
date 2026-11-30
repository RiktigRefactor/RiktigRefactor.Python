from shop import pricing
from shop.pricing import (
    quote as price_of,
)

from report import report

assert price_of("a", 2, qty=3) == ["a", 6]
assert pricing.quote("b", 5) == ["b", 5]
assert report() == ["r", 4]
