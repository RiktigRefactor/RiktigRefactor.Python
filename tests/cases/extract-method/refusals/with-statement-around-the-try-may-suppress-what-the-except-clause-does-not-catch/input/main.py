import contextlib


def total(first_text, second_text):
    first = 0
    with contextlib.suppress(TypeError):
        try:
            # [
            first = int(first_text)
            second = second_text + 1
            # ]
        except ValueError:
            return None
    return first


assert total("1", "x") == 1
