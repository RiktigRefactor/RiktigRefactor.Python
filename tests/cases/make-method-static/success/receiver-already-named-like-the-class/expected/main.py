class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def total(order, qty):
        return order.price * qty

    def double(self):
        return Order.total(self, 2)


assert Order(5).double() == 10
