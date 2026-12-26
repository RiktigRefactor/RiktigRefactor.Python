class Order:
    price = 2

    def double(self):
        self.price = self.price * 2


def prices(order):
    first = order.price + 1  # [order.price + 1]
    order.double()
    return first, order.price + 1


assert prices(Order()) == (3, 5)
