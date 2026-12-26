import contextlib


def parse(text):
    result = "default"
    with contextlib.suppress(ValueError):
        def _extracted1(text):
            value = int(text)
            return value
        return _extracted1(text)
    return result


assert [parse("7"), parse("x")] == [7, "default"]
