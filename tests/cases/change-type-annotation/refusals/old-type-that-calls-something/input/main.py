trace = []


def money():
    trace.append("money")
    return int


def double(price: money()):  # |price
    return price * 2


assert double(2) == 4
assert trace == ["money"]
