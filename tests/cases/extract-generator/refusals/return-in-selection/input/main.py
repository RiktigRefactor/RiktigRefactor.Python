def numbers(stop):
    # [
    if stop:
        return
    yield 1
    # ]
    yield 2


assert list(numbers(True)) == []
