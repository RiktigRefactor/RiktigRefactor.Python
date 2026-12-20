def numbers():
    x = 1

    class Holder:
        nonlocal x
        del x

    # [
    yield "after the class"
    yield x
    # ]


seen = []
try:
    for value in numbers():
        seen.append(value)
except NameError:
    pass
assert seen == ["after the class"]
