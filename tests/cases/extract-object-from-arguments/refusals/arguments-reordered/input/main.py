log = []


def note(value):
    log.append(value)
    return value


def quote(price, qty, tax):  # |quote
    return price * qty + tax


assert quote(price=note(1), tax=note(2), qty=note(3)) == 5
assert log == [1, 2, 3]
