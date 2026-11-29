def total(price, tax):
    return round(
# [
        price +  # before tax
        tax
# ]
    )


assert total(2, 3) == 5
