def compute(exponent):
    base = -2  # |base
    return base ** exponent, base.bit_length()


assert compute(2) == (4, 2)
