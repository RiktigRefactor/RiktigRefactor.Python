class Order:
    price = 2

    def double(self):
        self.price = self.price * 2


def prices(order):
    total = lambda order: order.price + 1
    first = total(order)
    order.double()
    return first, total(order)


assert prices(Order()) == (3, 5)
