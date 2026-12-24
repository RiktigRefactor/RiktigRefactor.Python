import runpy


class SaleOrder(runpy.run_module("orders")["Order"]):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
