class Order:
    def total(self):  # |total
        return 1


def show(order):
    return order.total()


assert show(Order()) == 1
