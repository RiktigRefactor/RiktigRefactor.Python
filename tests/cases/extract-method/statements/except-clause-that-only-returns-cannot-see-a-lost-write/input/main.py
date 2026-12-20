def total(first_text, second_text):
    try:
        # [
        first = int(first_text)
        second = int(second_text)
        # ]
    except ValueError:
        return None
    return first + second


assert total("1", "2") == 3
assert total("1", "x") is None
