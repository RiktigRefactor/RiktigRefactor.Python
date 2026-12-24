def first_even(items):
    def _extracted1(items):
        for item in items:
            if item % 2 == 0:
                return item
    return _extracted1(items)


assert first_even([1, 2, 3]) == 2
assert first_even([1, 3]) is None
assert first_even([]) is None
