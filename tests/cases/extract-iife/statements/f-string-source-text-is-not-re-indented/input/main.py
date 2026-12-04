def describe(a, b):
    # [
    text = f"{a +
    b = }"
    # ]
    return text


print(repr(describe(1, 2)))
assert describe(1, 2) == "a +\n    b = 3"
