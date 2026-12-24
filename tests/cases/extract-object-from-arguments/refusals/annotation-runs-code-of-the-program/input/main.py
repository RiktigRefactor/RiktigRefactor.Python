evaluated = []


class Tag:
    def __class_getitem__(cls, item):
        evaluated.append(item)
        return cls


def quote(sku, price: Tag["money"], qty=1):  # |quote
    return price * qty


assert quote("a", 2, 3) == 6
assert evaluated == []
