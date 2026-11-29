def total(price, tax):
    gross = (price +  # before tax
        tax)
    return round(
        gross
    )


assert total(2, 3) == 5
