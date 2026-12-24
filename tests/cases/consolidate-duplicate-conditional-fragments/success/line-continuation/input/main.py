def total(a, b, double):
    if double:  # |if
        a = a * 2
        result = a + \
            b
    else:
        result = a + \
            b
    return result


assert total(1, 2, True) == 4
assert total(1, 2, False) == 3
