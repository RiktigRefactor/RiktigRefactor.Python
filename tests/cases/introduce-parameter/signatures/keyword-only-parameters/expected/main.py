def total(price, *, count, tax):
    return price * count + tax


assert total(1, count=2, tax=5) == 7
