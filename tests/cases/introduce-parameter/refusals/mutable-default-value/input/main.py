def collect(item):
    found = []  # [[]]
    found.append(item)
    return found


assert [collect(1), collect(2)] == [[1], [2]]
