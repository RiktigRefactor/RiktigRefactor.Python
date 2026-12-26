def cost(kind):
    price = 35
    if kind is None:
        price = 0
    elif kind is True:  # |elif
        pass
    else:
        pass
    return price


assert [cost(None), cost(True), cost(1)] == [0, 35, 35]
