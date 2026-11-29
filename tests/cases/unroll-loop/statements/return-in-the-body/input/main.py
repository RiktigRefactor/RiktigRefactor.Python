trace = []


def first_even():
    for number in (1, 2, 3):  # |for
        trace.append(number)
        if number % 2 == 0:
            return number
    return None


assert first_even() == 2
assert trace == [1, 2]
