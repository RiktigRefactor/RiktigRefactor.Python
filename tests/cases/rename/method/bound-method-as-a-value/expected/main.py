class Order:
    def __init__(self):
        self.actions = [self.amount]
        self.price = 3

    def amount(self):
        return self.price


order = Order()
action = order.amount
assert action() + order.actions[0]() == 6
