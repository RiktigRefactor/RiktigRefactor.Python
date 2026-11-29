trace = []


def first_even():
    number = 1
    trace.append(number)
    if number % 2 == 0:
        return number
    number = 2
    trace.append(number)
    if number % 2 == 0:
        return number
    number = 3
    trace.append(number)
    if number % 2 == 0:
        return number
    return None


assert first_even() == 2
assert trace == [1, 2]
