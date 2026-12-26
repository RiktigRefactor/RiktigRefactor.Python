def total(price, count=1):
    return price * count + 5  # [5]


assert [total(1), total(1, 2), total(price=3)] == [6, 7, 8]
