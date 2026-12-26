def with_tax(amount):
    total = amount * 2
    return total


def invoice(amount):
    total = 10
    taxed = with_tax(amount)  # |with_tax
    return taxed + total


assert invoice(3) == 16
