def add_tax(price):
    return price + 5  # [5]


assert list(map(add_tax, [1, 2])) == [6, 7]
