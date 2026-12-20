def total(first_text, second_text):
    first = None
    try:
        try:
            # [
            first = int(first_text)
            second = int(second_text)
            # ]
        except ValueError if first is None else KeyError:
            return None
    except ValueError:
        return "first was assigned"
    return first + second


assert total("1", "x") == "first was assigned"
