from typing import Dict, List, Optional, Union, cast

from orders import GiftOrder, Invoice, Order


class Customer:
    last: Optional[Order] = None

    def __init__(self, invoice: Invoice):
        self.orders: List[Order] = []
        self.invoice = invoice

    def buy(self, order: Order) -> "Customer":
        self.orders.append(order)
        self.last = order
        return self

    def spent(self) -> int:
        return sum(order.amount() for order in self.orders)

    def owes(self) -> int:
        return self.invoice.total()


def largest(orders: Dict[str, Order]) -> Order:
    best = None
    for order in orders.values():
        if best is None or order.amount() > best.amount():
            best = order
    return cast(Order, best)


def describe(thing: Union[Order, Invoice]) -> str:
    if isinstance(thing, Invoice):
        return f"invoice of {thing.total()}"
    return f"order of {thing.amount()}"


customer = Customer(Invoice()).buy(Order([1, 2])).buy(GiftOrder([5]))
assert customer.spent() == 3
assert customer.owes() == 100
assert customer.last is not None and customer.last.amount() == 0
assert largest({"a": Order([1]), "b": Order([4])}).amount() == 4
assert describe(Order([7])) == "order of 7"
assert describe(Invoice()) == "invoice of 100"
