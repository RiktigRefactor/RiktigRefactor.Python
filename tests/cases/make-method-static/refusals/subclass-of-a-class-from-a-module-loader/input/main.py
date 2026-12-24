import importlib.util

spec = importlib.util.spec_from_file_location("copy_of_orders", "orders.py")
orders = importlib.util.module_from_spec(spec)
spec.loader.exec_module(orders)


class SaleOrder(orders.Order):
    def discount(self, price):
        return price - 1


assert SaleOrder().total() == 9
