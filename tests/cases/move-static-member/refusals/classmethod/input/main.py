class Pricing:
    RATE = 2


class Order:
    @classmethod
    def make(cls):  # |make
        return cls()

    def total(self):
        return 1


assert isinstance(Order.make(), Order)
