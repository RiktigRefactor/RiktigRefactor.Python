"""Order processing demo."""
import asyncio
import contextlib
import functools
from dataclasses import dataclass, field
from enum import Enum


class Status(Enum):
    NEW = 1
    PAID = 2
    SHIPPED = 3


@dataclass
class Item:
    sku: str
    qty: int
    price: float = 1.0
    tags: list = field(default_factory=list)

    @property
    def total(self):
        return self.qty * self.price


class Positive:
    def __set_name__(self, owner, name):
        self.slot = "_" + name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return getattr(obj, self.slot)

    def __set__(self, obj, value):
        if value <= 0:
            raise ValueError("must be positive")
        setattr(obj, self.slot, value)


class Plugin:
    registry = []

    def __init_subclass__(cls, prefix="p", **kw):
        super().__init_subclass__(**kw)
        cls.label = prefix + str(len(Plugin.registry))
        Plugin.registry.append(cls)


class Discount(Plugin, prefix="d"):
    rate = Positive()

    def __init__(self, rate):
        self.rate = rate

    def apply(self, amount):
        return amount * (1 - self.rate)


class Order:
    counter = 0

    def __init__(self, items, status=Status.NEW):
        Order.counter += 1
        self.number = Order.counter
        self.items = list(items)
        self.status = status
        self.log = []

    @functools.cached_property
    def subtotal(self):
        self.log.append("subtotal computed")
        return sum(i.total for i in self.items)

    def by_tag(self):
        groups = {}
        for item in self.items:
            for tag in item.tags or ["untagged"]:
                groups.setdefault(tag, []).append(item.sku)
        return {k: sorted(v) for k, v in sorted(groups.items())}


@functools.singledispatch
def describe(value):
    return "thing"


@describe.register
def _(value: int):
    return "int:" + str(value)


@describe.register
def _(value: list):
    return "list of " + str(len(value))


def running_average():
    total = 0.0
    count = 0
    average = None
    while True:
        value = yield average
        if value is None:
            break
        total += value
        count += 1
        average = total / count
    return count


def make_counter(start=0, step=1):
    current = start

    def bump(times=1):
        nonlocal current
        for _ in range(times):
            current += step
        return current

    def peek():
        return current

    return bump, peek


class Quiet(contextlib.AbstractContextManager):
    def __init__(self, *kinds):
        self.kinds = kinds
        self.caught = []

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None and issubclass(exc_type, self.kinds):
            self.caught.append(str(exc))
            return True
        return False


def classify(order):
    match order.status, len(order.items):
        case (Status.NEW, 0):
            return "empty"
        case (Status.NEW, n) if n > 2:
            return "big new"
        case (Status.PAID | Status.SHIPPED as st, n):
            return "done " + str(st.value) + " x" + str(n)
        case _:
            return "small new"


def parse_line(line, sep=","):
    parts = [p.strip() for p in line.split(sep)]
    result = None
    quiet = Quiet(ValueError, IndexError)
    with quiet:
        sku = parts[0]
        qty = int(parts[1])
        price = float(parts[2]) if len(parts) > 2 else 1.0
        tags = parts[3].split("|") if len(parts) > 3 else []
        result = Item(sku, qty, price, tags)
    return result, quiet.caught


async def fetch_price(sku, delay):
    await asyncio.sleep(delay)
    return sku, len(sku) * 1.5


async def fetch_all(skus):
    tasks = [fetch_price(s, 0) for s in skus]
    results = await asyncio.gather(*tasks)
    return dict(results)


def report(orders, *, width=10):
    lines = []
    grand = 0
    for order in orders:
        name = "order " + str(order.number)
        try:
            amount = order.subtotal
            grand += amount
        except TypeError as err:
            amount = -1
            lines.append("error: " + str(err)[:20])
        finally:
            lines.append(f"{name:<{width}}|{amount:>8.2f}|{classify(order)}")
    lines.append("=" * width + " " + format(grand, ".2f"))
    return lines


def main():
    raw = ["a1, 2, 3.5, x|y", "b2, 1", "bad, q", "c3, 4, 0.25, y", "short"]
    items = []
    problems = []
    for line in raw:
        item, caught = parse_line(line)
        if item is not None:
            items.append(item)
        problems.extend(caught)
    print([(i.sku, i.qty, i.price, i.tags, i.total) for i in items])
    print(problems)
    orders = [Order(items), Order(items[:1], Status.PAID), Order([]), Order([Item("z", "2")])]
    for line in report(orders, width=9):
        print(line)
    print(orders[0].by_tag(), orders[0].log, orders[0].subtotal, orders[0].log)
    print(describe(3), describe([1, 2]), describe("s"))
    avg = running_average()
    next(avg)
    seen = [avg.send(v) for v in (2, 4, 9)]
    try:
        avg.send(None)
    except StopIteration as stop:
        seen.append(stop.value)
    print(seen)
    bump, peek = make_counter(10, step=5)
    print(bump(), bump(2), peek())
    d = Discount(0.25)
    print(d.apply(200), Discount.label, [c.label for c in Plugin.registry])
    with Quiet(ValueError) as q:
        Discount(-1)
    print(q.caught)
    print(sorted(asyncio.run(fetch_all(["ab", "cde"])).items()))
    half = functools.partial(report, width=4)
    print(half(orders[2:3]))


if __name__ == "__main__":
    main()
