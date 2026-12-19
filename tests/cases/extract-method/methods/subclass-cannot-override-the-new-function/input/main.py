from accounts import Account


class Premium(Account):
    def fee_for(self, amount):
        return 0


assert Premium().charge(100) == 110
assert Premium().fee_for(100) == 0
