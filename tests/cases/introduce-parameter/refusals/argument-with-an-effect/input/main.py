def total(price):
    return price * 2  # [price * 2]


prices = [1, 2]
assert [total(prices.pop()), prices] == [4, [1]]
