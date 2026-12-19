class Pricing:
    RATE = 2

    @staticmethod
    def discount(amount):
        return amount - 1


class Order:
    def total(self, qty):
        return Pricing.discount(qty)


assert Order().total(3) == 2
