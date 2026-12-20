LIMIT = 100


class Pricing:
    def scale(self, n=LIMIT):
        return n


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Pricing().scale() == 100 and Order.LIMIT == 5
