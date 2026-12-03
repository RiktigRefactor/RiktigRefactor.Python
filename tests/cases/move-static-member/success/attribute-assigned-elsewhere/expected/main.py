class Pricing:
    RATE = 2
    LIMIT = 5


class Order:
    def total(self):
        return 1


Pricing.LIMIT = 7
assert Pricing.LIMIT == 7
