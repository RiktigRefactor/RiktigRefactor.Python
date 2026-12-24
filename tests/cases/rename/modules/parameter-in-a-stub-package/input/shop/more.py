def chunks(items, size):  # |size
    return [items[start : start + size] for start in range(0, len(items), size)]
