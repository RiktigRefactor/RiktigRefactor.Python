def all_and_last(data):
    last = "none"
    # [
    values = ((last := value) for value in data)
    # ]
    result = list(values)
    return result, last


print(all_and_last([1, 2]))
assert all_and_last([1, 2]) == ([1, 2], 2)
