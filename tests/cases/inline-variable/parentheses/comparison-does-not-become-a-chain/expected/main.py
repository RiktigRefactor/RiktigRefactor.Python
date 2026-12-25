def differs(a, b, c):
    return (a < b) != c


assert differs(1, 2, 2) is True
assert differs(1, 2, True) is False
