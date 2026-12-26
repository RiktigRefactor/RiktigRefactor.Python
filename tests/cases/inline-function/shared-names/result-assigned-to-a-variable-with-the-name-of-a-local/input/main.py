def with_tax(amount):
    total = amount * 2
    total = total + 1
    return total


def invoice(price):
    total = 10
    log = [total]
    total = with_tax(price + total)  # |with_tax
    return log, total


assert invoice(3) == ([10], 27)
