import typing


class Order:
    @staticmethod
    def total():  # |total
        return int


order = Order()


def show(price: "order.total()"):
    pass


assert typing.get_type_hints(show) == {"price": int}
