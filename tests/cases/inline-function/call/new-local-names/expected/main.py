def with_tax(amount):
    total = amount * 2
    return total + 1


def invoice(amount):
    total = 10
    subtotal = amount * 2
    return (subtotal + 1) + total


assert invoice(3) == 17
