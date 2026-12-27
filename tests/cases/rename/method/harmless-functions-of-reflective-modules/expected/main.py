import gc
import inspect
import pickle
import types


class Order:
    def amount(self):
        """The sum."""
        return 3

    def label(self):
        return str(self.amount())


def show(order, size=2):
    return order


assert Order().label() == "3"
assert inspect.isfunction(show) and not inspect.isclass(show)
assert list(inspect.signature(show).parameters) == ["order", "size"]
assert isinstance(Order().label, (str, types.MethodType))
assert pickle.dumps([1, 2]).endswith(b".")
gc.collect()
