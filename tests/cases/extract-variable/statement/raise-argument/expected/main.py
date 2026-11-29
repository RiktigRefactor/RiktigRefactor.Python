def message_for(code):
    return f"error {code}"


def fail(code):
    message = message_for(code)
    raise ValueError(message)


try:
    fail(7)
except ValueError as error:
    assert str(error) == "error 7"
else:
    raise AssertionError("no exception")
