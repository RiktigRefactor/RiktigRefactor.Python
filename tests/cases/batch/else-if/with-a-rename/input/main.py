def cost(kind):
    price = 35
    if kind is None:
        pass
    if True and kind is not None:
        price = 20
    if kind is False:
        price = 19
    else:
        if kind is True:
            price = 0
    return price


assert [cost(None), cost(False), cost(True), cost("adult")] == [35, 19, 0, 20]
