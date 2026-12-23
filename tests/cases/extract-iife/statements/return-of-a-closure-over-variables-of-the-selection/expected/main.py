def counter(start):
    def _extracted1(start):
        count = start
        step = lambda: count
        count += 1
        return step
    return _extracted1(start)


assert counter(1)() == 2
assert counter(5)() == 6
