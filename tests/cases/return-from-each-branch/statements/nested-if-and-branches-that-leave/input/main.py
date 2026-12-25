def label(number):
    text = ""
    if number < 0:
        raise ValueError(number)
    elif number == 0:
        return "none"
    elif number < 10:
        prefix = "few"
        if number == 1:
            text = "one"
        else:
            text = prefix + text  # |text
    else:
        text = "many"
    return text


assert [label(0), label(1), label(2), label(10)] == ["none", "one", "few", "many"]
try:
    label(-1)
except ValueError:
    pass
else:
    raise AssertionError("no error for a negative number")
