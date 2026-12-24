import importlib

found = importlib.import_module("orders").Order


class SaleOrder(found):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
