from _override import override


class Price:
    def __init__(self, amount):
        self.amount = amount

    def total(self):
        return self.amount


class Rounded(Price):
    def __init__(self, amount):  # |__init__
        self.amount = amount

    def total(self):
        return round(self.amount)


assert Rounded(2.4).total() == 2
