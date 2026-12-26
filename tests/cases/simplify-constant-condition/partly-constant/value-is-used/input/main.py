def is_true(value):
    return value is True


def cost(count):
    if is_true(count and True):  # |if
        return 0
    return 35


assert [cost(5), cost(0)] == [0, 35]
