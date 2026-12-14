def compute(exponent):
    return (-2) ** exponent, (-2).bit_length()


assert compute(2) == (4, 2)
