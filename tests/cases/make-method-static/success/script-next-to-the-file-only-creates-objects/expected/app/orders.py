class Order:
    @staticmethod
    def discount(order, price):
        return price

    def total(self):
        return Order.discount(self, 10)
