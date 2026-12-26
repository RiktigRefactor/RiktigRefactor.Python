class Order:
    def total(self) -> int:  # |total
        return 1


def show(order: Order) -> int:
    return order.total()


kinds = [Order]
assert show(kinds[0]()) == 1
