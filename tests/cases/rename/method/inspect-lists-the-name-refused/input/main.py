import inspect


class Order:
    def total(self):  # |total
        return 3

    def names(self):
        return [n for n, _ in inspect.getmembers(self) if not n.startswith("_")]


assert Order().names() == ["names", "total"]
