class Price:
    def __init__(self, amount):
        self.amount = amount

    def doubled(self):
        return self.amount * 2

    def total(self):
        amount = self.amount
        return amount * 2 + 1  # [amount * 2]


assert Price(4).total() == 9
assert Price(4).doubled() == 8
