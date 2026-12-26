class Order:
    def amount(self) -> int:
        return 1


def show(order: Order) -> int:
    return order.amount()


kinds = [Order]
assert show(kinds[0]()) == 1
