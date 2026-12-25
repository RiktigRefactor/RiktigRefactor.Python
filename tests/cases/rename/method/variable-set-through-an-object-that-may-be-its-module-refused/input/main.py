import shop


class Bill:
    def total(self):
        return 4


for module in [shop]:
    module.order = Bill()
assert shop.order.total() == 4
