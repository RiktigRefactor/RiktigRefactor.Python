def with_tax(amount):
    total = amount * 2
    return total


def invoice(amounts):
    total = 1
    shown = []
    for amount in amounts:
        shown.append(total)
        taxed = with_tax(amount)  # |with_tax
    return shown


assert invoice([3, 4]) == [1, 1]
