class Item:
    def __init__(self, name):
        self.name = name


def f(item, other):
    if item.name == "a":
        other.name = "b"
        return item.name == "a"  # [item.name == "a"]
    return None


shared = Item("a")
assert f(shared, shared) is False
