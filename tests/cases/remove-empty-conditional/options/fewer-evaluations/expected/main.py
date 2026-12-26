class Item:
    def __init__(self, quality):
        self.quality = quality


def update(item):
    return item.quality


assert update(Item(3)) == 3
