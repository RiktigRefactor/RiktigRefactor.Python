class Order:
    def __init__(self, items):
        self.items = items
        def _extracted1(self, items):
            self.total = 0
            if not items:
                return
            self.total = sum(items)
        return _extracted1(self, items)


assert Order([1, 2]).total == 3
assert Order([]).total == 0
