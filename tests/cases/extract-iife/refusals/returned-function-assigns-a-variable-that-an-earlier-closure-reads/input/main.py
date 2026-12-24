def make():
    count = 0
    readers.append(lambda: count)
    # [
    def increment():
        nonlocal count
        count += 1

    return increment
    # ]


readers = []
increment = make()
increment()
assert readers[0]() == 1
