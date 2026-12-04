def describe(a, b):
    def _extracted1(a, b):
        text = f"{a +
    b = }"
        return text
    text = _extracted1(a, b)
    return text


print(repr(describe(1, 2)))
assert describe(1, 2) == "a +\n    b = 3"
