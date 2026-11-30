def quote(price, qty):  # |quote
    return price * qty


assert list(map(quote, [2], [3])) == [6]
