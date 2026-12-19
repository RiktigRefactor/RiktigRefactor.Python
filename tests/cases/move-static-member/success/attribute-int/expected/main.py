class Pricing:
    RATE = 2
    LIMIT = 5


class Order:
    def total(self):
        return Pricing.LIMIT


assert Order().total() == 5
