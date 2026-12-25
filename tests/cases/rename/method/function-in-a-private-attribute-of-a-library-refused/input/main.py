import weakref

import shop


class Stub:
    def total(self):
        return 5


order = shop.Order()
label = weakref.WeakMethod(order.label)._func_ref()
assert label(Stub()) == 5
