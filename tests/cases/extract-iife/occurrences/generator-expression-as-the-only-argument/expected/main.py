def both(items):
    total = lambda items: (i for i in items)
    first = sum(total(items))
    items = [5]
    return first, list(total(items))


assert both([1, 2]) == (3, [5])
