def describe(a, b):
    # [
    text = f"{a +
    b = }"
    # ]
    return text


assert describe(1, 2) == "a +\n    b = 3"
