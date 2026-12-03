class Pricing:
    RATE = 2

    @staticmethod
    def price(qty):
        return Order.BASE * qty + TAX


TAX = 3


class Order:
    BASE = 10

    def total(self):
        return Pricing.price(2)


assert Pricing.price(2) == 23
