from pricing import rate as tax_rate


def total(price):  # |total
    return price * tax_rate()


assert total(2) == 4
