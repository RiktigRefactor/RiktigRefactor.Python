def pick(values, strict):
    last = None
    if strict:  # |if
        values = [v for v in values if v > 0]
        found = [v for v in values if (last := v) % 2]
    else:
        found = [v for v in values if (last := v) % 2]
    return found, last


assert pick([1, -3, 4], True) == ([1], 4)
assert pick([1, -3, 4], False) == ([1, -3], 4)
