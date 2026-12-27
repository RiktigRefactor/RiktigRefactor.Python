class Pricing:
    rate = 2


class Order:
    limit = 3

    @staticmethod
    def __contains__(item):  # |__contains__
        return item == "tea"


assert "tea" in Order()
assert Order.__contains__("tea")
