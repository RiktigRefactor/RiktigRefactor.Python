def make(numbers):
    made = []
    for number in numbers:
        # [
        double = number * 2
        made.append(double + offset for offset in range(2))
        # ]
    return made


assert [list(values) for values in make([1, 2, 3])] == [[6, 7], [6, 7], [6, 7]]
