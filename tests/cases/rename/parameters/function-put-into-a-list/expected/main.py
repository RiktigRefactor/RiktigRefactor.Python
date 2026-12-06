handlers = []


def double(amount):
    return amount * 2


handlers.append(double)
assert [h(3) for h in handlers] == [6]
