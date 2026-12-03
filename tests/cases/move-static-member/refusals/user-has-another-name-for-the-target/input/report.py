from order import Order


class Pricing:
    LIMIT = 9


def value(n):
    return Order.LIMIT + Pricing.LIMIT
