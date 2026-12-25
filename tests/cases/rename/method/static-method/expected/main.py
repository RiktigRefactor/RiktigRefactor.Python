class Order:
    @staticmethod
    def amount(price):
        return price * 2


assert Order.amount(2) + Order().amount(1) == 6
