def add(items, more):
    total = lambda items, more: items.append(more)
    total(items, more)
    more = 3
    total(items, more)
    return items


assert add([1], 2) == [1, 2, 3]
