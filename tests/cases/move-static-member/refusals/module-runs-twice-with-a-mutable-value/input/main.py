import other


class Source:
    ITEMS = []  # |ITEMS
    UNITS = 2


Source.ITEMS.append(1)
if __name__ == "__main__":
    other.add()
    assert Source.ITEMS == [1]
    print(Source.ITEMS)
