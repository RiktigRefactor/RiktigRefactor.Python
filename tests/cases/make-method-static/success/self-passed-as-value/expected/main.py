def describe(thing):
    return f"price {thing.price}"


class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def label(order):
        return describe(order)

    def show(self):
        return Order.label(self)


assert Order(5).show() == "price 5"
