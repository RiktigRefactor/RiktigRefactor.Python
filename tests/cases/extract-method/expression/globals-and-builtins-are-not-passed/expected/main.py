OFFSET = 10


def extracted(items):
    return len(items) + OFFSET

def count_with_offset(items):
    return extracted(items)


assert count_with_offset([1, 2, 3]) == 13
