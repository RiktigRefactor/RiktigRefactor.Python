class Pricing:
    RATE = 2


class Order:
    LIMIT = 5

    def total(self):
        return 1


assert Order.LIMIT == 5  # |LIMIT
