import contextlib


def parse(text, open):
    # [
    with open(text):
        number = int(text)
    # ]
    return number


assert parse("12", lambda text: contextlib.suppress(ValueError)) == 12
