class Account:
    def __init__(self):
        self._balance = 0

    @property
    def balance(self):
        return self._balance

    @balance.setter
    def balance(self, value):  # |value
        self._balance = value


account = Account()
account.balance = 3
assert account.balance == 3
