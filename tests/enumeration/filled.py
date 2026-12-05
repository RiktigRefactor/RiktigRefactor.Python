import collections
import functools
import operator
from collections import defaultdict
from collections.abc import AsyncGenerator, Mapping

released = []


class Resource:
    def __init__(self, label):
        self.label = label

    def __del__(self):
        released.append(self.label)


class Shelf:
    def __init__(self, items=None):
        self.items = items if items is not None else []

    def store(self, item):
        self.items.append(item)

    def __lshift__(self, item):
        self.store(item)
        return self


class Settings:
    def __init__(self, size):
        self.size = size

    def __len__(self):
        return 1

    def get(self, key, default=None):
        return self.size if key == "size" else default


class Steps:
    def __init__(self, name):
        self.name = name

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    async def asend(self, value):
        return value

    async def athrow(self, error):
        raise error

    async def aclose(self):
        return None


Mapping.register(Settings)


def keep(box, item):
    box.append(item)


def fill(box):
    box.append(Resource(f"filled {len(box)}"))


def by_a_bound_method():
    box = []
    put = box.append
    put(Resource("bound method"))
    print("filled", released)


def in_a_container():
    boxes = [[], {}]
    boxes[0].append(Resource("nested"))
    boxes[1].setdefault("first", []).append(Resource("setdefault"))
    print("filled", released)


def by_a_function():
    box = []
    keep(box, Resource("function"))
    print("filled", released)


def by_a_lambda():
    box = []
    (lambda target: target.append(Resource("lambda")))(box)
    print("filled", released)


def by_the_library():
    box = [[]]
    list(map(fill, box))
    functools.partial(keep, box[0])(Resource("partial"))
    operator.methodcaller("append", Resource("methodcaller"))(box)
    print("filled", released)


def by_its_factory():
    made = defaultdict(lambda: Resource("factory"))
    label = made["first"].label
    print(label, released)


def by_objects():
    shelf = Shelf()
    shelf.store(Resource("method"))
    shelf << Resource("operator")
    shelf.items.append(Resource("attribute"))
    alias = shelf.items
    alias.append(Resource("alias"))
    total = len(alias)
    queue = collections.deque([shelf])
    queue[0].store(Resource("through a queue"))
    print(total, len(queue), released)


def describe(subject):
    match subject:
        case {"size": size}:
            return f"size {size}"
        case AsyncGenerator():
            return "steps"
        case _:
            return "other"


for run in (
    by_a_bound_method, in_a_container, by_a_function, by_a_lambda, by_the_library, by_its_factory, by_objects,
):  # fmt: skip
    run()
    print(sorted(released))
    released.clear()
print(describe(Settings(3)), describe(Steps("a")), describe({"size": 4}), describe([]))
print(isinstance(Steps("b"), AsyncGenerator), len(Settings(2)), Steps("c").name)
