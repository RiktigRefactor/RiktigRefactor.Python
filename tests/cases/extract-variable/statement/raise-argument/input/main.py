def message_for(code):
    return f"error {code}"


def fail(code):
    raise ValueError(message_for(code))  # [message_for(code)]


try:
    fail(7)
except ValueError as error:
    assert str(error) == "error 7"
else:
    raise AssertionError("no exception")
