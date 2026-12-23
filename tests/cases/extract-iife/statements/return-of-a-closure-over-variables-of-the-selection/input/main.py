def counter(start):
    # [
    count = start
    step = lambda: count
    count += 1
    return step
    # ]


assert counter(1)() == 2
assert counter(5)() == 6
