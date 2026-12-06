handlers = []


def double(value):  # |value
    return value * 2


handlers.append(double)
assert [h(3) for h in handlers] == [6]
