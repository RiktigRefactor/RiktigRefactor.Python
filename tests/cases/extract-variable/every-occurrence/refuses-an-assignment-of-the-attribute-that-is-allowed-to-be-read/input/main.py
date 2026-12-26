class Item:
    name = "old"


def rename(item):
    before = item.name  # [item.name]
    item.name = "new"
    return before, item.name


assert rename(Item()) == ("old", "new")
