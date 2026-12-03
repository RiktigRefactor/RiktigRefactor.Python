class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


class Special(Order):
    pass


assert Special.LIMIT == 5
