def scale(
    price,  # in cents (not euros):
    factor=lambda: (2),
) -> int:  # scaled
    return price * factor()


assert scale(4) == 8
