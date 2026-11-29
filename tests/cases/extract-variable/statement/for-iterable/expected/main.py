trace = []


def source(count):
    trace.append("source")
    return range(count)


def total(count):
    result = 0
    numbers = source(count)
    for number in numbers:
        result += number
    return result


assert total(4) == 6
assert trace == ["source"]
