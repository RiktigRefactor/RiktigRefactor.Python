import contextlib


def extracted(text):
    value = int(text)
    return value

def parse(text):
    result = "default"
    with contextlib.suppress(ValueError):
        return extracted(text)
    return result


assert [parse("7"), parse("x")] == [7, "default"]
