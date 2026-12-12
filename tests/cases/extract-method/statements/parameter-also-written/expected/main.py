def extracted(items, extra):
    items = items + [extra]
    extra += 1
    return items, extra

def grow(items, extra):
    items, extra = extracted(items, extra)
    return items, extra


assert grow([1], 2) == ([1, 2], 3)
