def extracted(items):
    return items

def copy(items):
    return [v for v in extracted(items)]


assert copy([1, 2]) == [1, 2]
