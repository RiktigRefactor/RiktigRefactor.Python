def quote(price, qty):  # |quote
    return price * qty


assert quote(2, 3) == 6
assert globals()["quote"](4, 5) == 20
