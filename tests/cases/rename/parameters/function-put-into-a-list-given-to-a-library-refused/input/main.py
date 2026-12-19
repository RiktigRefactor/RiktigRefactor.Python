import functools

steps = []


def add(total, value):  # |value
    return total + value


steps.append(add)
assert functools.reduce(*steps, [1, 2, 3]) == 6
