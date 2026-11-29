def append_and_count(items):
    items.append(1)
    return len(items)


def describe(items):
    count = append_and_count(items)
    return items + [count]


assert describe([5]) == [5, 1, 2]
