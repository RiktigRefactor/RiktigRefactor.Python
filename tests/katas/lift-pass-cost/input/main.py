from prices import price

assert price("night", 30) == 0
assert price("1jour", 10) == 35
assert price("1jour", 30) == 35
assert price("1jour", 14) == 39
