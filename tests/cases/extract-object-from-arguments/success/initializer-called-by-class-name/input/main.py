from shop import Order

assert Order("a", 2, qty=3).line == ["a", 6]
assert Order("b", 5).doubled().line == ["b", 10]
