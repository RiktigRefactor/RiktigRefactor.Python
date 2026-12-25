class Order:
    @staticmethod
    def total(price):  # |total
        return price * 2


assert Order.total(2) + Order().total(1) == 6
