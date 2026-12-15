def total(first_text, second_text):
    try:
        def _extracted1(first_text, second_text):
            first = int(first_text)
            second = int(second_text)
            return first, second
        first, second = _extracted1(first_text, second_text)
    except ValueError:
        return None
    return first + second


assert total("1", "2") == 3
assert total("1", "x") is None
