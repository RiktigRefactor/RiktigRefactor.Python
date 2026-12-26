def add_tax(price, tax=5):
    return price + tax


assert list(map(add_tax, [1, 2])) == [6, 7]
