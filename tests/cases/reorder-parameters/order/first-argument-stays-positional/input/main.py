trace = []


def noted(value):
    trace.append(value)
    return value


def quote(sku, price, qty):  # |quote
    return sku, price, qty


assert quote(noted("pen"), noted(2), noted(3)) == ("pen", 2, 3)
assert trace == ["pen", 2, 3]
