class rate:
    pass


class Pricing:
    def total[T: rate](self, order):
        return order


class Order:
    LIMIT = 10

    @staticmethod
    def rate():  # |rate
        return 1


assert Pricing.total.__type_params__[0].__bound__ is rate
assert Order.rate() == 1
