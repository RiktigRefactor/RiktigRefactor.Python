def total(price):
    def with_fee(amount):  # |with_fee
        return amount + 1

    return with_fee(price)
