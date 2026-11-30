def totals(price, qty):
    shared = price * qty
    first = shared
    second = shared
    return first, second


assert totals(3, 4) == (12, 12)
