def scaled(value, factors=(1000, -2.5)):
    return value * factors[0] * factors[1]


def total():
    result = scaled(2)  # |scaled
    return result


assert total() == -5000.0
