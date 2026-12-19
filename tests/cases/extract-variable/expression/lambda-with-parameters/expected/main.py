def scaled(numbers, factor):
    scale = lambda number, /, *rest: number * factor
    return sorted(numbers, key=scale)


assert scaled([1, 3, 2], -1) == [3, 2, 1]
