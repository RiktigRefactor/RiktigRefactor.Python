class Item:
    def __init__(self, quality):
        self.quality = quality


def update(item):
    if item.quality > 0:  # |if
        pass
    return item.quality


assert update(Item(3)) == 3
