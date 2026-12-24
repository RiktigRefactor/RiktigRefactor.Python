namespace = {}
exec("double = lambda x: 2 * x", namespace)


def invoice(subtotal, rate):
    tax = subtotal * rate  # [subtotal * rate]
    return subtotal + tax


assert invoice(100, 2) == 300
assert namespace["double"](2) == 4
assert len(globals()) > 3
