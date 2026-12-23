def describe(items, strict):
    if count := len(items):  # |if
        if count > 2 if strict else count > 1:
            return count
    return 0


assert describe([1, 2, 3], True) == 3
assert describe([1, 2], True) == 0
assert describe([1, 2], False) == 2
assert describe([], False) == 0
