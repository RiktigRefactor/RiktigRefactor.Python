def scaled(numbers, factor):
    return sorted(numbers, key=lambda number, /, *rest: number * factor)  # [lambda number, /, *rest: number * factor]


assert scaled([1, 3, 2], -1) == [3, 2, 1]
