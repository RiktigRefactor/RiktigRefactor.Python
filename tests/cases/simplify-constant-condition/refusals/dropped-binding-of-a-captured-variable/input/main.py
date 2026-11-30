label = "global"


def outer():
    if 0:  # |if
        label = "outer"

    def inner():
        return label

    return inner


try:
    outer()()
    outcome = "returned"
except NameError:
    outcome = "unbound"
assert outcome == "unbound"
