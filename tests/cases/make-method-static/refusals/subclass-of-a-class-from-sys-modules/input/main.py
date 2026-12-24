import sys

import orders

found = sys.modules["orders"].Order


class SaleOrder(found):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
