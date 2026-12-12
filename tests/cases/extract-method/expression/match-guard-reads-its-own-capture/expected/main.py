def extracted(number, limit):
    return number > limit

def classify(value, limit):
    match value:
        case number if extracted(number, limit):
            return "big"
        case _:
            return "small"


assert classify(5, 3) == "big"
assert classify(1, 3) == "small"
