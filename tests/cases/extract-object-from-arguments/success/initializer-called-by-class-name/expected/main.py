from shop import Order, QuoteLine

assert Order("a", quote_line=QuoteLine(2, qty=3)).line == ["a", 6]
assert Order("b", QuoteLine(5)).doubled().line == ["b", 10]
