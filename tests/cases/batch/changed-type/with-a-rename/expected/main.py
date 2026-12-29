class Order:
    price = 3


def total(basket: Order):
    return basket.price


assert total(Order()) == 3
