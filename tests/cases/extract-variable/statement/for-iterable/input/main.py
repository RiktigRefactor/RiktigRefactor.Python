trace = []


def source(count):
    trace.append("source")
    return range(count)


def total(count):
    result = 0
    for number in source(count):  # [source(count)]
        result += number
    return result


assert total(4) == 6
assert trace == ["source"]
