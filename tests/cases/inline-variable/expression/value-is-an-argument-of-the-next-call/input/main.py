def total(items):
    amounts = sorted(items)  # |amounts
    return round(sum(amounts), 2)


assert total([1, 5]) == 6
