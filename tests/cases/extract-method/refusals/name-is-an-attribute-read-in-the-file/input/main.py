def price(amount, extras):
    return amount * 2 + extras.doubled  # [amount * 2]


class Extras:
    doubled = 1


assert price(4, Extras()) == 9
