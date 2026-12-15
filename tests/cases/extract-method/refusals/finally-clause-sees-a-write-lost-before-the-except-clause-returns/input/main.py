seen = []


def total(first_text, second_text):
    first = 0
    try:
        # [
        first = int(first_text)
        second = int(second_text)
        # ]
    except ValueError:
        return None
    finally:
        seen.append(first)
    return first + second


assert total("1", "x") is None
assert seen == [1]
