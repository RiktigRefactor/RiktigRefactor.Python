def f():
    value = 1
    value = 2  # |value
    return [value * item for item in range(2)]


assert f() == [0, 2]
