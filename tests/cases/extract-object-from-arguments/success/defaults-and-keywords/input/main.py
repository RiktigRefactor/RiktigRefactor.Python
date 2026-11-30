log = []


def note(value):
    log.append(value)
    return value


def quote(sku, price, qty=1, tax=0):  # |quote
    return [sku, price * qty + tax]


assert quote(note("a"), note(2), note(3)) == ["a", 6]
assert quote("b", 5) == ["b", 5]
assert quote("c", qty=note(4), price=note(5), tax=note(1)) == ["c", 21]
assert log == ["a", 2, 3, 4, 5, 1]
