class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def discount(amount: int):  # |discount
        return amount - 1

    def total(self):
        return 1


assert Order.discount(3) == 2
