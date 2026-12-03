class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def kind():  # |kind
        return super.__name__

    def total(self):
        return 1


assert Order.kind() == "super"
