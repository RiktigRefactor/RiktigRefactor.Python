import contextlib


def parse(text):
    result = "default"
    with contextlib.suppress(ValueError):
        # [
        value = int(text)
        return value
        # ]
    return result


assert [parse("7"), parse("x")] == [7, "default"]
