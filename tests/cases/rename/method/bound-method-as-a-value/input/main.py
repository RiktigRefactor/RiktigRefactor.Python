class Order:
    def __init__(self):
        self.actions = [self.total]
        self.price = 3

    def total(self):  # |total
        return self.price


order = Order()
action = order.total
assert action() + order.actions[0]() == 6
