def with_tax(amount):
    rate = 2
    return amount * rate


def invoice(amount):
    rate = 3
    amount = amount * rate
    rate = 2
    return (amount * rate) + 1


assert invoice(3) == 19
