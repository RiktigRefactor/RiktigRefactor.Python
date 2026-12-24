trace = []


def noted(value):
    trace.append(value)
    return value


def quote(sku, qty, price):
    return sku, price, qty


assert quote(noted("pen"), price=noted(2), qty=noted(3)) == ("pen", 2, 3)
assert trace == ["pen", 2, 3]
