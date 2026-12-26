def both(items):
    first = sum(i for i in items)
    items = [5]
    return first, list(i for i in items)  # [(i for i in items)]


assert both([1, 2]) == (3, [5])
