import contextlib
import functools


class Order:
    @functools.lru_cache(maxsize=None)
    def total(self):  # |total
        return 3

    @contextlib.contextmanager
    def opened(self):
        yield self.total()


class Discounted(Order):
    @staticmethod
    @functools.lru_cache(maxsize=None)
    def total():
        return 2


with Order().opened() as total:
    assert total == 3
with Discounted().opened() as total:
    assert total == 2
