def first_large(data):
    found = None
    # [
    is_found = any((found := value) > 2 for value in data)
    # ]
    return is_found, found


print(first_large([1, 3, 5]), first_large([]))
assert first_large([1, 3, 5]) == (True, 3)
assert first_large([]) == (False, None)
