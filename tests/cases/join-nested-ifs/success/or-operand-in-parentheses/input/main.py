def check(a, b, c):
    if a or b:  # |if
        if c:
            return True
    return False


assert check(1, 0, 0) is False
assert check(0, 1, 1) is True
assert check(0, 0, 1) is False
