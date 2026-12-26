def total(price, *, count):
    return price * count + 5  # [5]


assert total(1, count=2) == 7
