class Order:
    def __init__(self, items):
        self.items = items
        # [
        self.total = 0
        if not items:
            return
        self.total = sum(items)
        # ]


assert Order([1, 2]).total == 3
assert Order([]).total == 0
