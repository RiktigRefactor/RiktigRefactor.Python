def quote(price, qty=[]):  # |quote
    qty.append(price)
    return len(qty)


assert quote(1) == 1
assert quote(1) == 2
