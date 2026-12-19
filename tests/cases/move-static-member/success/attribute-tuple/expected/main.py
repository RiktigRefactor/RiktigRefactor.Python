class Pricing:
    RATE = 2
    LIMIT = (1, 2)


class Order:
    def total(self):
        return Pricing.LIMIT


assert Order().total() == (1, 2)
