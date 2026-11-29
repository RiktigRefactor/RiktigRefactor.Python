class Account:
    def __init__(self):
        self.balance = 10

    def fee(self, amount):
        return amount // 10

    def withdraw(self, amount):
        total = amount + self.fee(amount)  # [self.fee(amount)]
        self.balance -= total
        return self.balance


assert Account().withdraw(10) == -1
