def power(base, exponent, scale=2, *, value):
    return round(value)


def both(number):
    return power(-1, number, value=(-1) ** number * 2), power(number, 2, scale=number, value=number ** 2 * number), power(exponent=number, base=3, value=3 ** number * 2)


assert both(2) == (2, 8, 18)
