import contextlib


def parse(text):
    if text:
        # [
        with contextlib.suppress(ValueError):
            return int(text)
        # ]
    return "default"


assert [parse("7"), parse("x"), parse("")] == [7, "default", "default"]
