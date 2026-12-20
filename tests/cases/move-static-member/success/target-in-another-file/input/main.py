from pricing import Pricing


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Order.LIMIT == 5
