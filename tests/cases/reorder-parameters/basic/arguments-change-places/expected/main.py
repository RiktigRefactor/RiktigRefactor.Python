def quote(sku, qty, price):
    return f"{qty} {sku} for {price * qty}"


def order(sku, price):
    return quote(sku, 3, price)


assert order("pen", 2) == "3 pen for 6"
assert quote("cup", -1, 5) == "-1 cup for -5"
