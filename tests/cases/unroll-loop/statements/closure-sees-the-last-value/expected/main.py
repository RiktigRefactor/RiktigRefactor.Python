def make_readers():
    readers = []
    index = 0
    readers.append(lambda: index)
    index = 1
    readers.append(lambda: index)
    index = 2
    readers.append(lambda: index)
    return [reader() for reader in readers]


assert make_readers() == [2, 2, 2]
