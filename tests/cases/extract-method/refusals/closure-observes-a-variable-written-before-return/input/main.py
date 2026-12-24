readers = []


def publish():
    price = 1
    readers.append(lambda: price)
    # [
    price = 2
    return price
    # ]


assert publish() == 2
assert readers[0]() == 2
