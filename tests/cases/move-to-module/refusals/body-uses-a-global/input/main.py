import pricing

TAX = 1


def total(price):  # |total
    return price + TAX


assert total(1) == 2
