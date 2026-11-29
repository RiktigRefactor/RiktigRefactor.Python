class Counter:
    def __init__(self):
        self.count = 0


def bump(counter):
    counter.count = 1
    return 10


def add(counter):
    counter.count += bump(counter)  # [bump(counter)]
    return counter.count


assert add(Counter()) == 10
