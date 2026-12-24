def check(a, b):
    if a and b:  # |if
        a = 2
        # The last line of the body.

        # Another one.
    # Not of the body.
    return a


assert check(1, 1) == 2
assert check(1, 0) == 1
