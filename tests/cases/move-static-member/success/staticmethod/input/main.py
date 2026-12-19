class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def discount(amount):  # |discount
        return amount - 1

    def total(self, qty):
        return Order.discount(qty)


assert Order().total(3) == 2
