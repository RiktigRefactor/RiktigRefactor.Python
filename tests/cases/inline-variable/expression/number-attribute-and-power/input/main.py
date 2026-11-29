def compute():
    base = -2  # |base
    return base ** 2, base.bit_length()


assert compute() == (4, 2)
