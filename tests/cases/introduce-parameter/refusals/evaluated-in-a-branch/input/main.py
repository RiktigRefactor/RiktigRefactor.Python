def pop(items, wanted):
    if wanted:
        return items.pop()  # [items.pop()]
    return None


stock = [1, 2]
assert [pop(stock, False), pop(stock, True)] == [None, 2]
