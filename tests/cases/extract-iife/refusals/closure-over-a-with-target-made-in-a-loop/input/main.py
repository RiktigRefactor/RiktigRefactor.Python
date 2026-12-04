import contextlib


def make(numbers):
    made = []
    for number in numbers:
        # [
        with contextlib.nullcontext(number) as value:
            made.append(lambda: value)
        # ]
    return made


assert [function() for function in make([1, 2, 3])] == [3, 3, 3]
