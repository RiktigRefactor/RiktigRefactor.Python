def total(
    price,  # of one
    count,
):
    return price * count + 5  # [5]


assert (
    total(
        1,
        2,  # of these
    )
    == 7
)
