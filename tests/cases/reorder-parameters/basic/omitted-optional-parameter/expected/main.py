def join(a, c="c", b="b"):
    return a + b + c


assert join("1", b="2") == "12c"
assert join("1", "3", "2") == "123"
assert join("1") == "1bc"
assert join("1", c="3") == "1b3"
