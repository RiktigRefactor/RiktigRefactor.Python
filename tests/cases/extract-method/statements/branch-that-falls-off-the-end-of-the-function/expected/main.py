def extracted(number):
    if number > 99:
        return "huge"
    number = None

def describe(number):
    if number < 0:
        return "negative"
    elif number > 9:
        return extracted(number)
    else:
        return "small"


assert [describe(-1), describe(100), describe(10), describe(1)] == ["negative", "huge", None, "small"]
