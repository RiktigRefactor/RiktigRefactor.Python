def check(a, b):
    if a:  # |if
        if b:  # both are needed
            # The first line of the body.
            a = 2
            # The last line of the body.
    # Not of the body.
    return a


assert check(1, 1) == 2
assert check(1, 0) == 1
