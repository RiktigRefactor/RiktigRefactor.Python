def with_tax(amount):
    rate = 2
    return amount * rate


def invoice(amount):
    rate = 3
    amount = amount * rate
    return with_tax(amount) + 1  # |with_tax


assert invoice(3) == 19
