class Pricing:
    RATE = 2


TAX = 3


class Order:
    @staticmethod
    def price(qty):
        return qty * 10 + TAX

    def total(self):
        return Order.price(2)


assert Order().total() == 23
