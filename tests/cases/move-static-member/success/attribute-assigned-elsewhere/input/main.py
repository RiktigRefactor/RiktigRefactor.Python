class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


Order.LIMIT = 7
assert Order.LIMIT == 7
