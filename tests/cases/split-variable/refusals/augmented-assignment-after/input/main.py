def f():
    total = 1
    total = 5  # |total
    total += 1
    return total


assert f() == 6
