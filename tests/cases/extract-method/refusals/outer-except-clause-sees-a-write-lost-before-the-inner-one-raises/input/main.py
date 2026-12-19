def first_number(first_text, second_text):
    first = 0
    try:
        try:
            # [
            first = int(first_text)
            second = int(second_text)
            # ]
        except ValueError:
            raise
    except ValueError:
        return first
    return first + second


assert first_number("1", "x") == 1
