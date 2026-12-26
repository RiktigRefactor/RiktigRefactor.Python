def total(a, known):
    first = a + 1  # [a + 1]
    if known:
        b = a + 1
        del a
    try:
        return first, a + 1
    except UnboundLocalError:
        return first, None


assert total(1, False) == (2, 2)
assert total(1, True) == (2, None)
