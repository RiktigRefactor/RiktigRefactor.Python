total = 0


def f():
    global total
    total = 1
    total = 2  # |total
    return total


assert f() == 2
assert total == 2
