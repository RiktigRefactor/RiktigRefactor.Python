def total(a, b, double):
    if double:
        a = a * 2
        result = a + \
            b
        # doubled
    else:
        pass
        result = a + \
            b
    # the sum
    return result


assert total(1, 2, True) == 4
assert total(1, 2, False) == 3
