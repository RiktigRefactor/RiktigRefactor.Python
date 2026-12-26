import functools


@functools.lru_cache(maxsize=None)
def total(price):
    return price + 5  # [5]


assert total(1) == 6
