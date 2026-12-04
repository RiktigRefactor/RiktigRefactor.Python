import typing


class Order:  # |Order
    pass


Orders = typing.Optional["Order"]


def get(order: Orders):
    return order


assert typing.get_type_hints(get)["order"] == typing.Optional[Order]
print("found")
