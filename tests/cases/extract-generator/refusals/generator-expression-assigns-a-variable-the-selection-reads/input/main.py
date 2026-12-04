def first_and_last(data):
    last = "none"
    values = ((last := value) for value in data)
    # [
    yield next(values)
    yield last
    # ]


print(list(first_and_last([1, 2])))
assert list(first_and_last([1, 2])) == [1, 1]
