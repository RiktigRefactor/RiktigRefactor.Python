def add(items, more):
    items.append(more)  # [items.append(more)]
    more = 3
    items.append(more)
    return items


assert add([1], 2) == [1, 2, 3]
