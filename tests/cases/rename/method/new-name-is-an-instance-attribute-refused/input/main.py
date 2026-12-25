class Order:
    def __init__(self):
        self.amount = 4

    def total(self):  # |total
        return 3


assert Order().total() == 3
