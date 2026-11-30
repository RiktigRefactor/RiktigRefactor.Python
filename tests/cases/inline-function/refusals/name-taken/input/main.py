def with_tax(amount):
    total = amount * 2
    return total


def invoice(amount):
    total = 10
    return with_tax(amount) + total  # |with_tax


assert invoice(3) == 16
