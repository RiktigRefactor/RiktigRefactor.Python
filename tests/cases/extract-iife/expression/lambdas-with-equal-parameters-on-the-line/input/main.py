def functions(a, b):
    return [a + 1, lambda a: a + b, lambda a: a]  # [a + 1]


first, second, third = functions(1, 2)
assert (first, second(5), third(7)) == (2, 7, 7)
