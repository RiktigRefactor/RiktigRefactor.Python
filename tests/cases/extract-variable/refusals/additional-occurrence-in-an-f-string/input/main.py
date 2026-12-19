def show(price):
    first = price  # [price]#1
    return first, f"{price=}"


assert show(3) == (3, "price=3")
