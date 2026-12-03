class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


def read(Pricing):
    return Order.LIMIT


assert read(None) == 5
