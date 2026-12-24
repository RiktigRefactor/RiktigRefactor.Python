from orders import *


class SaleOrder(Order):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
