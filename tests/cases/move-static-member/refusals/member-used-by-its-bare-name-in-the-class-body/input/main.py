class Pricing:
    rate = 2


class Order:
    size = 4  # |size
    limit = size * 2


assert Order.limit == 8
