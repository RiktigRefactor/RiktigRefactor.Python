def scaled(value, factors=(1000, -2.5)):
    return value * factors[0] * factors[1]


def total():
    value = 2
    factors = (1000, -2.5)
    result = value * factors[0] * factors[1]
    return result


assert total() == -5000.0
