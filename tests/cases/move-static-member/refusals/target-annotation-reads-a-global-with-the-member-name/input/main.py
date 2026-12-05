LIMIT = int


class Pricing:
    rate: LIMIT = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Pricing.__annotations__ == {"rate": int} and Order.LIMIT == 5
