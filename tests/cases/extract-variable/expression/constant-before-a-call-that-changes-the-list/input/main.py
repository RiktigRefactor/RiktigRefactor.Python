def take(items):
    items.append(4)
    return items


def with_first(items):
    return [0] + take(items)  # [take(items)]


assert with_first([1]) == [0, 1, 4]
