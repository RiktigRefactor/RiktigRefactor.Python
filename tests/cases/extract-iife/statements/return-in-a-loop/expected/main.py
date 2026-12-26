def first_big(items, limit):
    seen = 0
    for item in items:
        seen += 1
        if item > limit:
            def _extracted1(item, seen):
                result = item * seen
                return result
            return _extracted1(item, seen)
    return seen


assert [first_big([1, 9, 2], 5), first_big([1, 2], 5)] == [18, 2]
