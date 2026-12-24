def check(a, b):
    if a and b:
        return True
    return False


assert check(1, 1) is True
assert check(1, 0) is False
