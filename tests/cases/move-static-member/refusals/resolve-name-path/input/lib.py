class Pricing:
    RATE = 1


class Order:
    @staticmethod
    def discount():  # |discount
        return "original"

    UNITS = 2


def report():
    return Order.discount()
