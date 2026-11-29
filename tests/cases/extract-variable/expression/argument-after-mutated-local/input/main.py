def append_and_count(items):
    items.append(1)
    return len(items)


def describe(items):
    return items + [append_and_count(items)]  # [append_and_count(items)]


assert describe([5]) == [5, 1, 2]
