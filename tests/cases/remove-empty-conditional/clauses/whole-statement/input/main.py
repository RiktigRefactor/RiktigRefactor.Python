def cost(age, kind):
    price = 35
    if kind is None:  # |if
        pass
    elif kind is True:
        pass
    else:
        pass
    if age < 6:
        price = 0
    return price


assert [cost(5, None), cost(50, True), cost(50, 1)] == [0, 35, 35]
