import orders

[FoundClass] = [c for c in object.__subclasses__() if c.__module__ == "orders"]


class SaleOrder(FoundClass):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
