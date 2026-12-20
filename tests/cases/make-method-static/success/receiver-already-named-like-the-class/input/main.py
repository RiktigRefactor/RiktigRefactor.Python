class Order:
    def __init__(self, price):
        self.price = price

    def total(order, qty):  # |total
        return order.price * qty

    def double(self):
        return self.total(2)


assert Order(5).double() == 10
