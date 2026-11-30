def quote(price, qty):  # |quote
    price = price + 1
    return price * qty


assert quote(1, 2) == 4
