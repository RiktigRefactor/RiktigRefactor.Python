def make(numbers):
    made = []
    for number in numbers:
        # [
        for step in range(number):
            made.append(lambda: step)
        # ]
    return made


assert [function() for function in make([1, 2, 3])] == [2] * 6
