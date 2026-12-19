seen = []


def report(numbers):
    for number in numbers:
        # [
        if (double := number * 2) and double > 2:
            seen.append(double)
        # ]


report([1, 2])
assert seen == [4]
