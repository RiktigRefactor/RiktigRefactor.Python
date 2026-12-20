import weakref


class Node:
    pass


def make():
    node = Node()
    ref = weakref.ref(node)
    # [
    node = None
    count = 1
    # ]
    return ref, count


ref, count = make()
assert ref() is None
assert count == 1
