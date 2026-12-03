class Pricing:
    LIMIT = 9


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Order.LIMIT == 5 and Pricing.LIMIT == 9
