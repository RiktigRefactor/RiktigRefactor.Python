def join(a, b="b", c="c"):  # |join
    return a + b + c


assert join("1", "2") == "12c"
assert join("1", "2", "3") == "123"
assert join("1") == "1bc"
assert join("1", c="3") == "1b3"
