def make(numbers):
    made = []
    for number in numbers:
        # [
        double = number * 2
        made.append(lambda: double)
        # ]
    return made


assert [function() for function in make([1, 2, 3])] == [6, 6, 6]
