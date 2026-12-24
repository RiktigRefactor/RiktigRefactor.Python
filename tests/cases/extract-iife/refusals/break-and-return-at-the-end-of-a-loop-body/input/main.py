def search(items):
    found = None
    for item in items:
        # [
        if item < 0:
            break
        if item > 9:
            return item
        # ]
    return found


assert search([1, -1, 10]) is None
assert search([1, 10]) == 10
