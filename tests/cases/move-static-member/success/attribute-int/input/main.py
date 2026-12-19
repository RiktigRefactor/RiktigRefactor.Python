class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return Order.LIMIT


assert Order().total() == 5
