class Pricing:
    RATE = 2


class Order:
    LIMIT = len("abc")  # |LIMIT

    def total(self):
        return 1


assert Order.LIMIT == 3
