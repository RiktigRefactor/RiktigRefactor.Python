import functools


class Pricing:
    RATE = 2


class Order:
    @functools.cache
    def discount(amount):  # |discount
        return amount - 1

    def total(self):
        return 1


assert Order.discount(3) == 2
