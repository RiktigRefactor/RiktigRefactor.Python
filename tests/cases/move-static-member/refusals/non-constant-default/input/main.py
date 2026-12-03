class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def discount(amount, step=len("a")):  # |discount
        return amount - step

    def total(self):
        return 1


assert Order.discount(3) == 2
