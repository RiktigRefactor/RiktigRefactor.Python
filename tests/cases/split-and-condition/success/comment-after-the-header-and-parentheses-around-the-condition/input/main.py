def check(a, b):
    if (a  # |if
            and b):  # both are needed
        return True
    return False


assert check(1, 1) is True
assert check(1, 0) is False
