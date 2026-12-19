import pkg


@pkg.curry
def size(mapping):
    return len(mapping)


assert size({"a": 1}) == 1
