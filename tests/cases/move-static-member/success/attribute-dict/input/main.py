class Pricing:
    RATE = 2


class Order:
    LIMIT = {"a": 1}  # |LIMIT

    def total(self):
        return Order.LIMIT


assert Order().total() == {"a": 1}
