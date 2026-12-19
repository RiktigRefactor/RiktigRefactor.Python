class Pricing:
    RATE = 2


class Order:
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert f"{Order.LIMIT=}" == "Order.LIMIT=5"
