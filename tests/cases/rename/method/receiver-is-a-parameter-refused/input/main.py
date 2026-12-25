class Order:
    def total(self):  # |total
        return 3



class Bill:
    def total(self):
        return 4


def label(priced):
    return priced.total()


assert label(Order()) + label(Bill()) == 7
