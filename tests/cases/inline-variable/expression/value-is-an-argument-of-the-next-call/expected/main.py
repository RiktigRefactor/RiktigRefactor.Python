def total(items):
    return round(sum((sorted(items))), 2)


assert total([1, 5]) == 6
