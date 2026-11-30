def total(a, b, double):
    if double:
        a = a * 2
    else:
        pass
    result = a + \
        b
    return result


assert total(1, 2, True) == 4
assert total(1, 2, False) == 3
