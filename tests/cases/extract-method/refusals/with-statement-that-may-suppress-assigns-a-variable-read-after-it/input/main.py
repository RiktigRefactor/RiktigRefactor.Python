import contextlib


def parse(text):
    # [
    with contextlib.suppress(ValueError):
        number = int(text)
    # ]
    return number


assert parse("12") == 12
