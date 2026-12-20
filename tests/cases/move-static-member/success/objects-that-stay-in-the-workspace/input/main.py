import functools
import logging
from collections import defaultdict
from dataclasses import dataclass


class T:
    OTHER = 0


class Item:
    PRICE = 3  # |PRICE

    def __init__(self, count=1):
        self.count = count

    def total(self):
        return self.count * Item.PRICE


@dataclass
class Line:
    item: Item


class Basket:
    def __init__(self):
        self.items = []
        self.by_name = defaultdict(Item)

    def add(self, item):
        self.items.append(item)

    def total(self, key):
        return sum(key(item) for item in sorted(self.items, key=key))


basket = Basket()
basket.add(Item(2))
basket.add(Line(Item()).item)
logging.getLogger("x").debug("%s", basket.items[0])
assert basket.total(lambda item: item.total()) == 9
assert basket.by_name["apple"].total() == 3
assert functools.partial(Item.total, Item(4))() == 12
assert isinstance(basket.items[0], Item)
