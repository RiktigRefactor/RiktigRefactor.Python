class Order:
    def total(self):  # |total
        return 3


order = Order()
from other import *

assert order.total() == 4
