_Order__limit = 7


class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def limit():  # |limit
        return __limit

    def total(self):
        return 1


assert Order.limit() == 7
