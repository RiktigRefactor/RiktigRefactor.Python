class __Limits:
    LOW = 1


class Order:
    SIZE = 2
    LIMIT = 3  # |LIMIT

    def limit(self):
        return Order.LIMIT


assert Order().limit() == 3
