def drain(items):
    count = 0
    while items.pop():  # [items.pop()]
        count += 1
    return count


assert drain([0, 1, 1]) == 2
