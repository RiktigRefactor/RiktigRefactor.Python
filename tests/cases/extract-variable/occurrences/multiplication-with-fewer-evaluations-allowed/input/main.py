def totals(price, qty):
    first = price * qty  # [price * qty]
    second = price * qty
    return first, second


assert totals(3, 4) == (12, 12)
