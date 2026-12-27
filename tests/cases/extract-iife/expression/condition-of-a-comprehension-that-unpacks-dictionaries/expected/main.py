def merged(items):
    return {**each for each in items if (lambda each: len(each) > 1)(each)}


assert merged([{"a": 1, "b": 2}, {"c": 3}]) == {"a": 1, "b": 2}
