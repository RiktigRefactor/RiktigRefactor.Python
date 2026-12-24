def quote(sku, price, qty):  # |quote
    return f"{qty} {sku} for {price * qty}"


def order(sku, price):
    return quote(sku, price, 3)


assert order("pen", 2) == "3 pen for 6"
assert quote("cup", 5, -1) == "-1 cup for -5"
