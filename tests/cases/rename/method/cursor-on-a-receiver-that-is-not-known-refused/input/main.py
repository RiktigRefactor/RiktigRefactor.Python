class Order:
    def total(self):
        return 3


def label(priced):
    return priced.total()  # |total


assert label(Order()) == 3
