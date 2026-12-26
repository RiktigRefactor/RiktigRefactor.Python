def with_tax(amount):
    total = amount * 2
    total = total + 1
    return total


def invoice(price):
    total = 10
    log = [total]
    amount = price + total
    total = amount * 2
    total = total + 1
    return log, total


assert invoice(3) == ([10], 27)
