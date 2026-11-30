def first_known(codes):
    for code in codes:
        kind = 0
        if code > 10:
            kind = 1
        if kind == 1:  # |if
            return "big"
        if kind == 0:
            continue
    return "none"


assert first_known([1, 20]) == "big"
assert first_known([1, 2]) == "none"
