class Counter:
    def __init__(self, start: int):
        self.count = start  # |count

    @property
    def is_empty(self) -> bool:
        return self.count == 0


class Page:
    def __init__(self):
        self.count = 10


def add(counter: Counter, page: Page) -> None:
    counter.count += page.count


counter = Counter(0)
assert counter.is_empty
add(counter, Page())
assert counter.count == 10
