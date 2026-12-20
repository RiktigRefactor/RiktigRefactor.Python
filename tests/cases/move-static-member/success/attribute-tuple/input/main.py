class Pricing:
    RATE = 2


class Order:
    LIMIT = (1, 2)  # |LIMIT

    def total(self):
        return Order.LIMIT


assert Order().total() == (1, 2)
