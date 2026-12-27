def merged(items):
    return {**each for each in items if len(each) > 1}  # [len(each) > 1]


assert merged([{"a": 1, "b": 2}, {"c": 3}]) == {"a": 1, "b": 2}
