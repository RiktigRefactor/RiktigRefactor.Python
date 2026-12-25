def differs(a, b, c):
    is_less = a < b  # |is_less
    return is_less != c


assert differs(1, 2, 2) is True
assert differs(1, 2, True) is False
