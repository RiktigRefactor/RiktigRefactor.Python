def append_to(item, items=[]):
    items.append(item)
    return items


def twice():
    append_to(1)
    return append_to(2)  # |append_to


assert twice() == [1, 2]
