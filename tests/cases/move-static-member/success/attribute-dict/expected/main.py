class Pricing:
    RATE = 2
    LIMIT = {"a": 1}


class Order:
    def total(self):
        return Pricing.LIMIT


assert Order().total() == {"a": 1}
