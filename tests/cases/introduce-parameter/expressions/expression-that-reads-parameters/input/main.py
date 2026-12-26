def power(base, exponent, scale=2):
    return round(base ** exponent * scale)  # [base ** exponent * scale]


def both(number):
    return power(-1, number), power(number, 2, scale=number), power(exponent=number, base=3)


assert both(2) == (2, 8, 18)
