def fee_for(amount):
    return amount + amount // 10

class Account:
    def charge(self, amount):
        return fee_for(amount)
