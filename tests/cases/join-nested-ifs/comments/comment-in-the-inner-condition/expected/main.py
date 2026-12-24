def check(a, b, c):
    if a and (b  # the usual case
                or c):
        return True
    return False


assert check(1, 0, 1) is True
assert check(1, 0, 0) is False
