class Account:
    def charge(self, amount):
        return amount * 2 + 1  # [amount * 2]


assert Account().charge(1) == 3
