class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


order = Order()
assert order.LIMIT == 5
