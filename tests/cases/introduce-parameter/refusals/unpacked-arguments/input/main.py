def total(price, count=1):
    return price * count + 5  # [5]


prices = [1, 2]
assert total(*prices) == 7
