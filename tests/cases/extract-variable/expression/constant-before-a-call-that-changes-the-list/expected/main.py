def take(items):
    items.append(4)
    return items


def with_first(items):
    taken = take(items)
    return [0] + taken


assert with_first([1]) == [0, 1, 4]
