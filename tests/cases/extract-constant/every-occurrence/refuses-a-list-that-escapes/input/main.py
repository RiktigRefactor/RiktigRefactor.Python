def add(item):
    if item in [1, 2]:  # [[1, 2]]
        return []
    found = [1, 2]
    found.append(item)
    return found


assert add(3) == [1, 2, 3]
assert add(4) == [1, 2, 4]
assert add(1) == []
