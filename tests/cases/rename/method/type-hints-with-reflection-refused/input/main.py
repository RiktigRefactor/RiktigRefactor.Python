class Order:
    def total(self) -> int:  # |total
        return 1


def show(order: Order, name: str) -> int:
    return order.total() + getattr(order, name)()


assert show(Order(), "total") == 2
