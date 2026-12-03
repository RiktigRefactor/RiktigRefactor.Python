class Pricing:
    RATE = 2


class Order:
    def discount(amount):  # |discount
        return amount - 1

    def total(self):
        return 1


assert Order.discount(3) == 2
