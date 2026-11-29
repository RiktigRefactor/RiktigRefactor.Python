def a(key):
    return {1: "x", 2: "y"}[key]  # [{1: "x", 2: "y"}]


def b(key):
    return {
        1: "x",  # one
        2: "y",
    }[key]


assert a(1) == b(1) == "x"
