def extracted(first_text, second_text):
    first = int(first_text)
    second = int(second_text)
    return first, second

def total(first_text, second_text):
    try:
        try:
            first, second = extracted(first_text, second_text)
        except ValueError as error:
            raise LookupError(first_text) from error
    except LookupError:
        return None
    return first + second


assert total("1", "2") == 3
assert total("1", "x") is None
