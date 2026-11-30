from shop import pricing
from shop.pricing import (
    quote as price_of, QuoteLine,
)

from report import report

assert price_of("a", quote_line=QuoteLine(2, qty=3)) == ["a", 6]
assert pricing.quote("b", pricing.QuoteLine(5)) == ["b", 5]
assert report() == ["r", 4]
