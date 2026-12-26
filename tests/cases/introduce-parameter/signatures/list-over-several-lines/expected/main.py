def total(
    price,  # of one
    count,
    tax,
):
    return price * count + tax


assert (
    total(
        1,
        2,  # of these
        5,
    )
    == 7
)
