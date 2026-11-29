def make_readers():
    readers = []
    for index in range(3):  # |for
        readers.append(lambda: index)
    return [reader() for reader in readers]


assert make_readers() == [2, 2, 2]
