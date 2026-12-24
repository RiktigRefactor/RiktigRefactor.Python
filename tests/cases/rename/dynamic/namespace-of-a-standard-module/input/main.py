import operator


def helper():  # |helper
    return 1


assert [f for n, f in vars(operator).items() if n == "add"][0](1, 2) == 3
assert helper() == 1
