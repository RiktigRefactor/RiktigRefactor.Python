def check(a, b):
    if (a and  # |if
            # b is checked only when a is true
            b):
        return True
    return False


assert check(1, 1) is True
assert check(1, 0) is False
