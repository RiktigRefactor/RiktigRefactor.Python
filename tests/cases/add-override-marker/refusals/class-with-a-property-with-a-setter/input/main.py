from _override import override


class Price:
    amount = 1

    @property
    def total(self):
        return self.amount


class Rounded(Price):  # |Rounded
    @property
    def total(self):
        return self.amount + 1

    @total.setter
    def total(self, amount):
        self.amount = amount


rounded = Rounded()
rounded.total = 5
assert rounded.total == 6
