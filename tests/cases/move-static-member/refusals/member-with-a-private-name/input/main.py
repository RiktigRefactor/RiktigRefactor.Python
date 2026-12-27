class Pricing:
    rate = 2


class Order:
    limit = 3

    @staticmethod
    def __double(number):  # |__double
        return number * 2

    @staticmethod
    def quadruple(number):
        return Order.__double(Order.__double(number))


assert Order.quadruple(3) == 12
