def total(items):
    size = len(items)  # |size
    return lambda: size


items = [1]
read = total(items)
items.append(2)
assert read() == 1
