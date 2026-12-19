LIMIT = 100


class Pricing:
    DOUBLE = LIMIT * 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Pricing.DOUBLE == 200 and Order.LIMIT == 5
