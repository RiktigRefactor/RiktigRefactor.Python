def check(a, b):
    if a:  # |if
\
        if b:
            return True
    return False


assert check(1, 1) is True
assert check(1, 0) is False
