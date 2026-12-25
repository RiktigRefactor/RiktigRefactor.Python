class Order:
    def amount(self):
        return 3


class Bill:
    def __init__(self):
        self.amount = 5

    def label(self):
        return self.amount


assert Order().amount() + Bill().label() == 8
