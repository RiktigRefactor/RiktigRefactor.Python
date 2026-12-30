from _override import override


class Price:
    amount = 2.4

    @property
    def total(self):
        return self.amount


class Rounded(Price):
    # Whole kronor only.
    @property
    # as the bank does
    def total(self):  # |total
        return round(self.amount)


assert Rounded().total == 2
