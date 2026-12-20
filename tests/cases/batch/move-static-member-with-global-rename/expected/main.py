class Pricing:
    RATE = 2

    @staticmethod
    def price(qty):
        return qty * 10 + SALES_TAX


SALES_TAX = 3


class Order:
    def total(self):
        return Pricing.price(2)


assert Order().total() == 23
