class Pricing:
    RATE = 2
    LIMIT = 5


class Order:
    def total(self):
        return 1


assert Pricing.LIMIT == 5
