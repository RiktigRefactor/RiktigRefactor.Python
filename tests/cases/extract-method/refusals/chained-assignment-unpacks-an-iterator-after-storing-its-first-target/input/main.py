def split(values):
    first = second = third = fourth = None
    try:
        first, second = third, fourth = iter(values)  # [first, second = third, fourth = iter(values)]
    except ValueError:
        pass
    return first, second, third, fourth


assert split([1, 2]) == (1, 2, None, None)
