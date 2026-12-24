def quote(
    sku,  # what
    qty,  # how many
    # in cents,
    # without tax (see below)
    price,
):
    return sku, price, qty


assert quote(
    "pen",
    3,  # three
    # the list price
    250  # cents, (not euros)
) == ("pen", 250, 3)
assert quote("cup",  # a cup
             2,
             # cheap
             99) == ("cup", 99, 2)
