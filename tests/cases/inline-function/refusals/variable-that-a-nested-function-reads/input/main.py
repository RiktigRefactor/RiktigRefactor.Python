def with_tax(amount):
    total = amount * 2
    return amount + 1


def invoice(amount):
    total = 10
    later = lambda: total
    taxed = with_tax(amount)  # |with_tax
    return taxed + later()


assert invoice(3) == 14
