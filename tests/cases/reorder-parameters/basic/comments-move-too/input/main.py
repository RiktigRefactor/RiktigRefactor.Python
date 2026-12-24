def quote(  # |quote
    sku,  # what
    # in cents,
    # without tax (see below)
    price,
    qty,  # how many
):
    return sku, price, qty


assert quote(
    "pen",
    # the list price
    250,  # cents, (not euros)
    3  # three
) == ("pen", 250, 3)
assert quote("cup",  # a cup
             99,  # cheap
             2) == ("cup", 99, 2)
