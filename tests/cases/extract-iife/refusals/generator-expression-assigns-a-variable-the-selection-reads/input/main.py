def first_and_last(data):
    last = "none"
    values = ((last := value) for value in data)
    # [
    result = [next(values), last]
    # ]
    return result


print(first_and_last([1, 2]))
assert first_and_last([1, 2]) == [1, 1]
