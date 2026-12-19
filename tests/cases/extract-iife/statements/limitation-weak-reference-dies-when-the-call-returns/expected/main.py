import weakref


class Node:
    pass


def make():
    node = Node()
    ref = weakref.ref(node)
    def _extracted1():
        node = None
        count = 1
        return node, count
    node, count = _extracted1()
    return ref, count


ref, count = make()
assert ref() is None
assert count == 1
