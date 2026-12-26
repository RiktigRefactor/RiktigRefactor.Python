class Counter:
    def __init__(self, start: int):
        self.amount = start

    @property
    def is_empty(self) -> bool:
        return self.amount == 0


class Page:
    def __init__(self):
        self.count = 10


def add(counter: Counter, page: Page) -> None:
    counter.amount += page.count


counter = Counter(0)
assert counter.is_empty
add(counter, Page())
assert counter.amount == 10
