def cost(kind):
    price = 35
    if kind is None:  # |if
        pass
    elif kind is True:
        price = 0
    return price


assert [cost(None), cost(True)] == [35, 0]
