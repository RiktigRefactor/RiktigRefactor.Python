def check(a, b, c):
    if a or b and c:  # |if
        return True
    return False


assert check(1, 0, 0) is True
assert check(0, 1, 0) is False
assert check(0, 1, 1) is True
