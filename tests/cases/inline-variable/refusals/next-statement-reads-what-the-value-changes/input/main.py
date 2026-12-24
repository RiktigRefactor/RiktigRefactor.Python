def total(items):
    last = items.pop()  # |last
    return len(items) * last


assert total([1, 2, 5]) == 10
