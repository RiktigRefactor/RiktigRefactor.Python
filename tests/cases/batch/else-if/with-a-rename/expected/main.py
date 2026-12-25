def cost(ticket):
    price = 35
    if ticket is not None:
        price = 20
    if ticket is False:
        price = 19
    elif ticket is True:
        price = 0
    return price


assert [cost(None), cost(False), cost(True), cost("adult")] == [35, 19, 0, 20]
