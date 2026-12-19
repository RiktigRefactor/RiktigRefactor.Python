class Pricing:
    RATE = 2


TAX = 3


class Order:
    BASE = 10

    @staticmethod
    def price(qty):  # |price
        return Order.BASE * qty + TAX

    def total(self):
        return Order.price(2)


assert Order.price(2) == 23
