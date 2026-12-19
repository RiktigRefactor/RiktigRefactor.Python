class Base:
    pass


class Pricing:
    RATE = 2


class Order(Base):
    LIMIT = 5  # |LIMIT

    def total(self):
        return 1


assert Order.LIMIT == 5
