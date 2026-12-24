def functions(a, b):
    return [(lambda a: a + 1)(a), lambda a: a + b, lambda a: a]


first, second, third = functions(1, 2)
assert (first, second(5), third(7)) == (2, 7, 7)
