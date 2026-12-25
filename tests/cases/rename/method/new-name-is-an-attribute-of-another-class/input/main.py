class Order:
    def total(self):  # |total
        return 3


class Bill:
    def __init__(self):
        self.amount = 5

    def label(self):
        return self.amount


assert Order().total() + Bill().label() == 8
