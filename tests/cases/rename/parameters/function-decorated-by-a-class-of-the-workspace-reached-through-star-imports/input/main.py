import pkg


@pkg.curry
def size(d):  # |d
    return len(d)


assert size({"a": 1}) == 1
