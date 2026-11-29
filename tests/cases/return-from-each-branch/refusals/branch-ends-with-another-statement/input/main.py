calls = []


def label(number):
    if number > 9:
        text = "big"
    else:
        text = "small"
        calls.append(text)
    return text  # |text


assert label(10) == "big"
assert label(1) == "small"
assert calls == ["small"]
