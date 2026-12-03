class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return Pricing.RATE


class Pricing:
    RATE = 2


assert Order().total() == 2
