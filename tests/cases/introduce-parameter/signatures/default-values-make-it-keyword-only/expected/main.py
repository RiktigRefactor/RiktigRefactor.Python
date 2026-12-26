def total(price, count=1, *, tax):
    return price * count + tax


assert [total(1, tax=5), total(1, 2, tax=5), total(price=3, tax=5)] == [6, 7, 8]
